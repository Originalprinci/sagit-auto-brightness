# fix_brightness_curve.py
# Rewrite the automatic-brightness arrays inside the sagit vendor overlay.
#
# Stock pair (lux -> backlight 0..255):
#
#   levels    : 1 2 3 4 5 6 8 13 17 21 26 30 34 140 310 400 500 600 1000 1200 1500 3000 3500 4000
#   backlight : 2 2 2 3 3 5 5 12 12 20 20 39 39  43  43  55  55  63   63   84   93  105  200  240  255
#
# Two things make it feel abrupt:
#
#   1. Backlight 2 and 3 are repeated at adjacent lux steps, then jumps to 12.
#      At the bottom of the range a single step nearly doubles the perceived
#      brightness, because perception is roughly logarithmic.
#   2. Nothing changes between lux 140 and 400 (43 -> 55), then 600 -> 1000
#      (63 -> 200) throws the panel from a quarter to nearly full output.
#
# The replacement keeps 25 entries but redistributes them: the low end is
# given smaller relative steps and the 400-1500 lux region gets gentler
# transitions so no single step dominates.
import re
import sys

NEW_LEVELS = [
    2, 3, 5, 7, 10, 14, 19, 26, 35, 47, 63, 84,
    112, 150, 200, 265, 350, 470, 630, 850, 1150, 1600, 2200, 3000,
]

NEW_BACKLIGHT = [
    4, 5, 7, 9, 12, 16, 21, 27, 34, 43, 54, 67,
    82, 99, 118, 139, 160, 181, 201, 220, 237, 249, 255, 255, 255,
]


def replace_array(xml, name, values):
    """Replace the <integer-array name="..."> body with the given items."""
    pat = re.compile(
        r'(<integer-array\s+name="%s"\s*>)(.*?)(</integer-array>)' % re.escape(name),
        re.S,
    )
    body = "\n".join("        <item>%d</item>" % v for v in values)
    new = r"\1\n%s\n    \3" % body
    out, n = pat.subn(new, xml)
    if n != 1:
        raise SystemExit("could not replace %s (matches=%d)" % (name, n))
    return out


def main():
    path = sys.argv[1]
    xml = open(path, encoding="utf-8").read()

    # config_autoBrightnessLevels holds len(backlight) - 1 entries.
    levels = NEW_LEVELS[: len(NEW_BACKLIGHT) - 1]
    xml = replace_array(xml, "config_autoBrightnessLevels", levels)
    xml = replace_array(xml, "config_autoBrightnessLcdBacklightValues", NEW_BACKLIGHT)

    open(path, "w", encoding="utf-8").write(xml)

    print("levels    (%d): %s" % (len(levels), levels))
    print("backlight (%d): %s" % (len(NEW_BACKLIGHT), NEW_BACKLIGHT))


if __name__ == "__main__":
    main()
