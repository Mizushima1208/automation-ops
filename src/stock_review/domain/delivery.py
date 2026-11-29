"""Delivery evidence policy; SMTP acceptance is not inbox delivery."""

def receipt_state(receipt, report_date, slot):
    if receipt.get('date') != report_date or receipt.get('slot') != slot:
        return None
    accepted = receipt.get('accepted')
    if receipt.get('state') == 'accepted' and isinstance(accepted, list) and accepted:
        return 'accepted'
    if receipt.get('state') == 'in-flight':
        return 'in-flight'
    return 'unknown'
