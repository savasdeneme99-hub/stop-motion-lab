"""Build a stable shot timeline once and render only the gaps between fixed poses."""
from math import ceil, sqrt

def keys(n, review=False):
    if n < 5 or (n <= 9 and not review):
        return []
    count = min(9, max(4, 1 + ceil((n - 1) / 10)))
    return [round(i * (n - 1) / (count - 1)) for i in range(count)]

def schedule(n, anchors):
    """Yield (new positions, previous pose, next anchor). No overlapping frames."""
    bounds = anchors or [-1, n]
    for left, right in zip(bounds, bounds[1:]):
        for start in range(left+1, right, 9):
            yield list(range(start, min(right, start+9))), start-1, right

def mouths(sc, positions, fps, words, scene_start):
    speaker = sc.get('speaker', '').strip()
    silent = ('All visible characters, including background characters, are silent. '
              'Keep every mouth closed, lips together and jaw still, identical resting shape across poses. '
              'No lip sync, teeth, talking or mouth opening, even when a reference has an open mouth. '
              'Show emotion with eyes, brows and posture.')
    if not speaker:
        return 'Any narration is off camera. '+silent
    cues = []
    for k in positions:
        start = (scene_start+k)/fps
        # Use the actual word intervals, including words crossing a sheet boundary.
        active = [w['word'].strip() for w in words
                  if w['start'] < start+1/fps and w['end'] > start]
        if active:
            cues.append(f"{k+1} " + ' '.join(active))
    if not cues:
        return silent
    return (f'Only the designated speaker ({speaker}) may move their lips, only at the listed poses. '
            'Keep that mouth closed and still in all pauses. All other characters, including background '
            'characters, must keep their mouths closed and jaws still throughout. Never print words. '
            'Spoken words by pose: '+', '.join(cues))

def description(sc, n, positions, fps, roles, words, scene_start, style='', stage='motion', correction=''):
    side = ceil(sqrt(len(positions)))
    times = ', '.join(f'{k+1} ({100*k/max(n-1,1):.1f}%)' for k in positions)
    parts = [
        'Create one 16:9 image for frame-by-frame stop motion playback. '
        + (f'Make an exact {side} column x {side} row grid of equally sized full-bleed 16:9 stills. '
           'No spacing or gutters. Read left to right, top to bottom. '
           if side > 1 else 'One full-bleed still. '),
        'No grid lines, numbers, labels, captions or writing. Keep identity, clothing, set, lighting and camera stable unless a change is requested. Follow the visual style in the brief.',
        'Visual brief for this one shot: ' + sc['visual'],
        'Art direction: '+style if style else '',
        f'One continuous action across {n} poses at {fps} poses/second. Required poses (number, progress) in order: {times}.',
        'Attachments in order: ' + ' | '.join(roles) if roles else '',
    ]
    if stage=='anchors':
        parts.append('These are the key moments spanning the entire shot. Show starting state first, then successive distinct phases of the motion, ending in its final state. Perform each beat only once. Keep left/right screen direction and character placement consistent.')
        if correction:
            parts.append('Revised direction for the key poses: '+correction)
    elif stage=='gap':
        parts.append('Only fill the transition between the indicated boundary images. The first cell advances one step from the previous boundary. Do not draw either boundary again. Continue the existing displacement and body positions toward the next anchor, with correct spacing for remaining steps. Never restart the story or repeat a completed beat. If the action is complete, continue its aftermath.')
    else:
        parts.append('Advance by one small step per pose, without repeating the whole action.')
    if sc.get('motion')=='loop':
        parts.append('Show exactly one seamless cycle with the next movement returning to the start.')
    if side*side>len(positions):
        parts.append(f'After {len(positions)} required stills, repeat the last still in remaining cells.')
    parts.append(mouths(sc,positions,fps,words,scene_start))
    return '\n'.join(filter(None,parts))


def layout(s,i):
    """Map drawing indices to exposure slots without changing audio or duration."""
    sc=s['scenes'][i]
    n=sc['frames']
    if sc.get('motion')=='hold':return [0],[]
    if sc.get('motion')=='loop':return list(range(min(n,s['fps']))),[]
    if sc.get('stride',1)>1:
        slots=list(range(0,n,sc['stride']))
        if slots[-1]!=n-1:slots.append(n-1)
    else:slots=list(range(n))
    return slots,keys(len(slots),s.get('review',False)) if s.get('timeline') else []


def configure(s,rows):
    for sc,row in zip(s['scenes'],rows):
        stride=1
        if s.get('adaptive') and not sc.get('speaker') and sc['motion']=='action' and sc['frames']>=12:
            stride={'still':3,'gentle':2}.get(row.get('density'),1)
        sc['stride']=stride
        sc['fixedCamera']=bool(row.get('fixedCamera'))
        sc['fixedScale']=bool(row.get('fixedScale')) and sc['fixedCamera']
    return s['scenes']
