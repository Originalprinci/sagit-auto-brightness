#!/usr/bin/env python
# tune_debounce.py
#
# Tune the automatic-brightness response timing in the sagit vendor overlay.
#
# AOSP's AutomaticBrightnessController combines three things:
#
#   mAmbientLightHorizon  - a long window (default 16 s) over which ambient
#       lux is averaged. Because the estimate barely moves for a small or
#       brief change, this is what makes "a small change does not trigger an
#       adjustment" true. It is the effective dead-band.
#
#   mBrighteningLightDebounce - once the brightening hysteresis threshold is
#       crossed, how long the condition has to persist before the screen
#       actually brightens.
#
#   mDarkeningLightDebounce - the same for darkening. Stock uses a longer
#       value here because the eye is more sensitive to the screen getting
#       darker.
#
# The requested policy is a 4 s confirmation for both directions while keeping
# the 16 s horizon as the "ignore small changes" filter.
import re
import sys

NEW_VALUES = {
    "config_autoBrightnessBrighteningLightDebounce": 4000,
    "config_autoBrightnessDarkeningLightDebounce": 4000,
    "config_autoBrightnessAmbientLightHorizon": 16000,
}


def set_integer(xml, name, value):
    pat = re.compile(
        r'(<integer\s+name="%s"\s*>)(\s*-?\d+\s*)(</integer>)' % re.escape(name)
    )
    out, n = pat.subn(lambda m: m.group(1) + str(value) + m.group(3), xml)
    if n != 1:
        raise SystemExit("could not set %s (matches=%d)" % (name, n))
    return out


def main():
    path = sys.argv[1]
    xml = open(path, encoding="utf-8").read()

    for name, value in NEW_VALUES.items():
        xml = set_integer(xml, name, value)
        print("%-50s = %d" % (name, value))

    open(path, "w", encoding="utf-8").write(xml)


if __name__ == "__main__":
    main()
