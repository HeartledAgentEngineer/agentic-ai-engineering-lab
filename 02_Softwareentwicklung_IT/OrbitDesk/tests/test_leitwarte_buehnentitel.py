import re

from master_schalter.leitwarte_ui import render_html


def test_fenster_beschriftung_und_abstand():
    html = render_html()
    assert '<div id="fenster"><span>Branches in Arbeit</span><span>Pull Requests · CI-Pipeline</span></div>' in html
    rule = re.search(r'#fenster\s*\{([^}]*)\}', html)
    assert rule is not None
    css = re.sub(r'\s+', '', rule.group(1))
    assert 'padding:6px14px;' in css
    assert 'padding-inline:max(14px,calc(min(420px,28vw)+24px-16.816vw));' in css
    for width in (1006, 1162, 1348, 1902):
        card_width = min(420, 0.28 * width)
        stage_start = 0.16816 * width
        padding = max(14, card_width + 24 - stage_start)
        left_gap = stage_start + padding - (12 + card_width)
        right_gap = (width - 12 - card_width) - (width - stage_start - padding)
        assert left_gap >= 8, (width, left_gap)
        assert right_gap >= 8, (width, right_gap)
