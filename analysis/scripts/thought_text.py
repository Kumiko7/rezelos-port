"""The bracket style of an inner-thought line's msg_text.

Read from the client and the recordings (docs/findings.md, "Thought brackets"). The client does not lay brackets
out: TextPanel.SetText hands msg_text to TextMeshPro as it is (trimmed of line feeds only) and the scenario text
carries no tags. In the frames a thought opens with a full-width （ and closes with a full-width ） right after
the last character; the later rows of some thoughts start one full-width cell in, under the character after the
bracket, and of others flush with the bracket. So the indent is a 　 written into some texts, and only the frame
says which. The OCR reads the brackets as ASCII ( ), drops the row-starting 　, reads the blank right half of a
full-width ！/？ before the closing bracket as a 　, and sometimes loses the opening bracket or reads it as 「.

thought_style() writes a text in that style with a given indent; variants() lists the styles a text may have
for a detector or the text check to choose from by rendering (thought_brackets.py, verify_text.py).
"""

import itertools

OPEN = '(（'
CLOSE = ')）'
SP = ' 　'


def _closes_nothing(text):
    """A trailing ) or ） with no opening bracket before it."""
    return text.rstrip(SP)[-1:] in CLOSE and sum(text.count(c) for c in OPEN) < sum(text.count(c) for c in CLOSE)


def is_thought(text):
    return bool(text) and (text[0] in OPEN or _closes_nothing(text) or (text[0] == '「' and '」' not in text
                                                                          and text.rstrip(SP)[-1:] in CLOSE))


def thought_style(text, indent=None, opener=False, closer=False):
    """msg_text with full-width brackets. indent: True / False puts / takes away the 　 that starts each later
    row, a list of bools does it row by row (a row may be flush while another is indented: 4312:159's row
    opening with 『); None keeps the rows as they are. opener: give a text that closes a thought without opening it its （
    (the OCR lost it, or read it as 「). closer: end an open thought with the ） the OCR lost (a thought may also
    run on into the next box, so only the frame says). A text that is not a thought is returned unchanged."""
    if not is_thought(text):
        return text
    if text[0] == '「' and text.rstrip(SP)[-1:] in CLOSE and '」' not in text:
        text = text[1:]
        opener = True
    if opener and text[0] not in OPEN:
        text = '（' + text
    rows = text.split('\n')
    if rows[0][0] in OPEN:
        rows[0] = '（' + rows[0][1:]
        if indent is not None:
            flags = list(indent) if isinstance(indent, (list, tuple)) else [indent] * (len(rows) - 1)
            flags += [False] * (len(rows) - 1 - len(flags))
            rows[1:] = [('　' if f else '') + r.lstrip(SP) for f, r in zip(flags, rows[1:])]
    last = rows[-1].rstrip(SP)
    if last[-1:] in CLOSE or (last[-1:] == '」' and text[0] in OPEN and '「' not in text):    # 」: a misread ）
        last = last[:-1].rstrip(SP) + '）'
    elif closer and rows[0][0] in OPEN:
        last += '）'
    rows[-1] = last
    return '\n'.join(rows)


def variants(text):
    """The styles a thought's text may have: {(opener, indent, closer): text} with indent a tuple of one bool per
    later row, distinct texts only. A text that opens with a bracket keeps it; one that only closes is tried as it
    is and with its （ restored; an open one without its ） is tried with and without."""
    if not is_thought(text):
        return {}
    out = {}
    openers = (False,) if text[0] in OPEN or text[0] == '「' else (False, True)
    for op in openers:
        for ind in itertools.product((False, True), repeat=text.count('\n')):
            for cl in (False, True):
                t = thought_style(text, ind, op, cl)
                if t not in out.values():
                    out[(op, ind, cl)] = t
    return out
