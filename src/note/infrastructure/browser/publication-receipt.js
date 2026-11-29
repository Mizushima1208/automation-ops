import crypto from 'node:crypto';
import { assertPublishedHeadings } from './editor-body.js';
import fs from 'node:fs';
import path from 'node:path';

const validKey = key => typeof key === 'string' && /^n[a-z0-9]{6,30}$/.test(key);
const validUser = username => typeof username === 'string' && /^[A-Za-z0-9_]{1,64}$/.test(username);
const hashPayload = config => crypto.createHash('sha256').update(JSON.stringify(config)).digest('hex');

function durableWrite(file, data, createOnly) {
    const dir = path.dirname(file);
    fs.mkdirSync(dir, {recursive:true, mode:0o700});
    const tmp = path.join(dir, `.${path.basename(file)}.${crypto.randomUUID()}`);
    try {
        const fd = fs.openSync(tmp, 'wx', 0o600);
        try {
            fs.writeFileSync(fd, JSON.stringify(data, null, 2) + '\n');
            fs.fsyncSync(fd);
        } finally { fs.closeSync(fd); }
        if (createOnly) fs.linkSync(tmp, file); // atomic claim, never overwrites competing receipt
        else fs.renameSync(tmp, file);
        const dirFD = fs.openSync(dir, 'r');
        try { fs.fsyncSync(dirFD); }
        finally { fs.closeSync(dirFD); }
    } finally {
        try { fs.unlinkSync(tmp); }
        catch (e) { if (e.code !== 'ENOENT') throw e; }
    }
}

export function loadPublicationReceipt(receiptPath, config) {
    const payloadHash = hashPayload(config);
    const slot = config.publication_slot;
    if (slot !== undefined && (!/^\d{4}-\d{2}-\d{2}$/.test(slot) || new Date(slot).toISOString().slice(0,10) !== slot))
        throw new Error('Invalid publication slot');
    let receipt = null;
    function read() {
        try {
            const fd = fs.openSync(receiptPath, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
            try {
                const stat = fs.fstatSync(fd);
                if (!stat.isFile() || stat.size > 16384) throw new Error('Bad receipt file');
                receipt = JSON.parse(fs.readFileSync(fd, 'utf8'));
            } finally { fs.closeSync(fd); }
        } catch (e) {
            if (e.code === 'ENOENT') receipt = null;
            else throw e;
        }
        if (receipt) {
            if (typeof receipt !== 'object' || Array.isArray(receipt)
                || !receipt.payloadHash || receipt.payloadHash !== payloadHash
                || receipt.title !== config.title || (slot && receipt.slot && receipt.slot !== slot))
                throw new Error('Receipt identity mismatch');
            if (receipt.noteKey && !validKey(receipt.noteKey)) throw new Error('Invalid note key');
        }
        return receipt;
    }
    function write(update, {claim=false}={}) {
        const current = read();
        if (claim && current) throw new Error('Publication already claimed');
        if (!claim && current?.status === 'published' && update.status !== 'published') return current;
        if (current?.noteKey && update.noteKey && current.noteKey !== update.noteKey) throw new Error('Receipt note key changed');
        if (update.noteKey && !validKey(update.noteKey)) throw new Error('Invalid note key');
        const next = {
            ...current, payloadHash, title:config.title, ...(slot ? {slot} : {}),
            ...update, checkedAt:new Date().toISOString(),
        };
        durableWrite(receiptPath, next, claim);
        return next;
    }
    return {read, write};
}

export async function reconcilePublication({store, config, username, fetcher=fetch}) {
    const unknown = reason => ({ok:false, status:'unknown', reason});
    let rec;
    try { rec = store.read(); }
    catch { return unknown('invalid_or_changed_receipt'); }
    if (!rec?.noteKey) return unknown('no_saved_note_key');
    if (!validUser(username)) return unknown('account_unverified');
    const key = rec.noteKey;
    try {
        const controls = () => ({redirect:'error', signal:AbortSignal.timeout(12000)});
        const res = await fetcher(`https://note.com/api/v3/notes/${key}`, controls());
        if (!res.ok) return unknown('public_api_unavailable');
        const {data:d} = await res.json();
        if (!d || d.status !== 'published' || d.name !== config.title
            || d.user?.urlname !== username || ![0, '0'].includes(d.price))
            return unknown('public_metadata_mismatch');
        const lead = config.body.split('\n').find(line => line.length >= 30 && !/^[#*\[|>]/.test(line));
        if (lead && !(d.body || '').includes(lead.slice(0,30))) return unknown('public_body_mismatch');
        if (config.verify_section_headings === true) {
            try { assertPublishedHeadings(config.body, d.body || ''); }
            catch { return unknown('public_section_headings_mismatch'); }
        }
        const coverExpected = Boolean(config.eyecatch_image || config.images?.[0]);
        if (coverExpected && !d.eyecatch) return unknown('public_cover_missing');
        if (/\[IMG:\d+\]/.test(d.body || '')) return unknown('unresolved_image_markers');
        const images = ((d.body || '').match(/<img\b/g) || []).length;
        const expected = (config.section_images?.length || (config.eyecatch_image ? 0 : Math.max(0,(config.images?.length || 0) - 1))) + (config.footer_images?.length || 0);
        if (images < expected) return unknown('public_images_missing');
        const url = `https://note.com/${username}/n/${key}`;
        const page = await fetcher(url, controls());
        if (!page.ok) return unknown('public_page_unavailable');
        store.write({noteKey:key,status:'published',url,imageCount:images,cover:Boolean(d.eyecatch)});
        return {ok:true,status:'public_confirmed',noteKey:key,url,imageCount:images};
    } catch { return unknown('public_verification_incomplete'); }
}
