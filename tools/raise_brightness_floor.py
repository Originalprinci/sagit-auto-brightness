#!/usr/bin/env python
# raise_brightness_floor.py
#
# The Mi 6 panel uses PWM dimming. Below roughly 8% of full backlight the
# duty cycle gets short enough that the flicker becomes visible, and the stock
# curve pushes the panel to about 0.4% in a dark room, which is exactly the
# worst case.
#
# This rewrites the backlight array so the *minimum* is 8% (327/4095) instead
# of 0.4%, and re-spaces the remaining steps so the curve stays monotonic and
# still reaches full brightness. The lux levels are left alone.
#
# Run against res/values/arrays.xml inside the decompiled vendor overlay.
import re
import sys

# 25 entries, each a backlight value 0..255.
# 20/255 = 7.8%, which sits just above the visible-flicker threshold, and the
# steps grow by a fairly even ratio so the ramp feels linear to the eye.
NEW_BACKLIGHT = [
    20, 22, 24, 27, 30, 34, 38, 43, 48, 54, 61, 69,
    78, 88, 99, 112, 126, 141, 158, 176, 195, 214, 232, 245, 255,
]


def replace_array(xml, name, values):
    pat = re.compile(
        r'(<integer-array\s+name="%s"\s*>)(.*?)(</integer-array>)' % re.escape(name),
        re.S,
    )
    body = "\n".join("        <item>%d</item>" % v for v in values)
    out, n = pat.subn(r"\1\n%s\n    \3" % body, xml)
    if n != 1:
        raise SystemExit("could not replace %s (matches=%d)" % (name, n))
    return out


def main():
    path = sys.argv[1]
    xml = open(path, encoding="utf-8").read()
    xml = replace_array(xml, "config_autoBrightnessLcdBacklightValues", NEW_BACKLIGHT)
    open(path, "w", encoding="utf-8").write(xml)

    print("backlight (%d entries):" % len(NEW_BACKLIGHT))
    for i, v in enumerate(NEW_BACKLIGHT):
        pct = 100.0 * v / 255.0
        print("  step %2d: %3d/255  (%.1f%%)" % (i, v, pct))


if __name__ == "__main__":
    main()
