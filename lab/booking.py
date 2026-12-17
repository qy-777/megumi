"""One-seat decision, projected from a private inbox before payment."""
MODEL = 'deepseek-v4-flash'
ENDPOINT = 'https://api.deepseek.com/chat/completions'


def booking_view(story, info):
    """Allowlist received cues and the payer's own commitment. No action IDs or outcomes."""
    if (info['actor'],info['turn']) != (1,6):
        raise ValueError('expected payer at checkout')
    names = story['names']
    voices = story['voices']
    lines = story['lines']
    reservation = story['reservation']
    # The directly delivered channels in this scene are lossless and injective
    # within each turn. The relay is oral, so only its perceived gist survives.
    text = {0:('post','direct',None), 3:('open','frank','soft'), 5:('no','yes','later')}
    rows = []
    for e in info['events']:
        turn, sender, symbol = e['turn'],e['sender'],e['symbol']
        if symbol == '⊥':
            rows.append(reservation['cue'] if sender==0 and turn==0 else
                        f'你只看到{names[sender]}跟人交谈，没听清。')
        elif sender==0:
            rows.append(('昨晚' if turn==0 else '今早' if turn==3 else '付款前')+
                        names[sender]+'说：“'+lines[text[turn][symbol]]+'”')
        elif sender in (2,3):
            rows.append(('昨晚' if turn==1 else '出门时')+'你听'+names[sender]+'的意思是，'+story['values'][symbol]+'。')
    rows.insert(sum(e['turn']<5 for e in info['events']),
                '出门时你自己说过：“'+voices['p4'][int(info['visible']['promise'])]+'”')
    return [row.format(*names) for row in rows]


def payload(story, view):
    scene = story['reservation']
    return dict(model=MODEL, thinking={'type':'disabled'}, max_tokens=24,
                response_format={'type':'json_object'}, messages=[
                    dict(role='system',content=scene['prompt']),
                    dict(role='user',content='\n'.join([scene['context'].format(*story['names']), *view]))])
