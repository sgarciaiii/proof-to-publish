"""hello's thumbnail concepts, read by the engine's thumbs.py (cd engines/tool-shorts && python3 -I thumbs.py examples/hello).

A concept: key (the file name), lines [(style, text)] with style light | bold | tpill (the black pill), art (HTML drawn
with film.py's parts: phone, laptop, term_lines, qr_svg, and its stylesheet) and text_top (px from the top for the words).
Keep the words off the title: the tile and the title should say different things.
"""
import film  # the engine's film.py (thumbs.py puts the engine on the path before loading this file)

_TERM = film.term_lines(["$ build.py hello timeline", "3 shots, 3 lines", "$ build.py hello film check",
                         "<b>Check passed</b>"], "t")

CONCEPTS = [
    {"key": "A-one-file",
     "lines": [("light", "the whole Short is"), ("tpill", "one file")],
     "art": film.laptop(f'<div class="term">{_TERM}</div>', x=230, y=980, w=620),
     "text_top": 300},
    {"key": "B-phone",
     "lines": [("bold", "3 things."), ("light", "zero editing")],
     "art": film.phone('<div style="padding:90px 34px;font:700 50px Helvetica Neue,Arial;color:#111">Times every word<br><br>'
                       'Draws every card<br><br>Mixes the sound</div>', y=860),
     "text_top": 260},
]
