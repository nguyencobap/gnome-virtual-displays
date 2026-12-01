# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate display profiles and build a temporary Mutter logical layout."""
import json


def parse_displays(raw):
    displays = json.loads(raw)
    if not isinstance(displays, list):
        raise ValueError("Virtual displays must be a list")
    replacements = set()
    primary = 0
    for display in displays:
        if not isinstance(display, dict):
            raise ValueError("Each virtual display must be an object")
        for dimension, minimum in [("width", 1), ("height", 1)]:
            value = display.get(dimension)
            if type(value) is not int or not minimum <= value <= 16384:
                raise ValueError(f"{dimension.title()} must be between {minimum} and 16384 pixels")
        replacement = display.get("replace")
        if not isinstance(replacement, str):
            raise ValueError("Choose a physical display to replace or add alongside")
        if replacement:
            if replacement in replacements:
                raise ValueError("A physical display can only be replaced once")
            replacements.add(replacement)
        if type(display.get("primary")) is not bool:
            raise ValueError("Primary display must be a boolean")
        primary += display["primary"]
    if primary > 1:
        raise ValueError("Only one virtual display can be primary")
    return displays


def monitor_config(state):
    modes = {spec[0]: next((mode[0] for mode in choices if mode[6].get("is-current")), None)
             for spec, choices, _properties in state[1]}
    return [(x, y, scale, transform, primary,
             [(spec[0], modes[spec[0]], {}) for spec in monitors])
            for x, y, scale, transform, primary, monitors, _properties in state[2]]


def replacement_targets(original, displays):
    primary = next(item for item in original if item[4])
    targets = []
    for display in displays:
        replacement = display["replace"]
        target = primary if replacement == "@primary" else next(
            (item for item in original if any(spec[0] == replacement for spec in item[5])), None)
        if replacement and target is None:
            raise ValueError(f"Selected display is not active: {replacement}")
        if target is not None and len(target[5]) > 1:
            raise ValueError("Unmirror the physical display before replacing it")
        if target is not None and any(target is other for other in targets):
            raise ValueError("A physical display can only be replaced once")
        targets.append(target)
    return targets


def build_layout(original, current, displays, connectors):
    targets = replacement_targets(original, displays)
    virtual = {spec[0]: item for item in monitor_config(current) for spec in item[5]}
    modes = {(spec[0], mode[0]): mode for spec, choices, _properties in current[1] for mode in choices}
    result = [item for item in original if not any(item is target for target in targets)]
    def logical_width(item):
        mode = modes[(item[5][0][0], item[5][0][1])]
        return round(mode[2 if item[3] % 2 else 1] / item[2])

    rightmost = max(original, key=lambda item: item[0] + logical_width(item))
    right, append_y = rightmost[0] + logical_width(rightmost), rightmost[1]
    for display, connector, target in zip(displays, connectors, targets, strict=True):
        item = virtual[connector]
        mode = modes[(connector, item[5][0][1])]
        if (mode[1], mode[2]) != (display["width"], display["height"]):
            raise ValueError(f"Virtual display did not negotiate {display['width']}×{display['height']}")
        x, y = target[:2] if target else (right, append_y)
        scale = 1.0
        result.append((x, y, scale, 0, display["primary"], item[5]))
        if target is None:
            right = x + round(display["width"] / scale)
    laid_out = result
    if any(targets):
        # Resized replacements need a connected layout; append-only leaves physical positions untouched.
        laid_out = []
        x = 0
        for item in sorted(result, key=lambda value: (value[1], value[0])):
            laid_out.append((x, 0, item[2], item[3], item[4], item[5]))
            x += logical_width(item)
    preferred = next((item for item in laid_out if item[4] and any(
        spec[0] in connectors for spec in item[5])), None)
    preferred = preferred or next((item for item in laid_out if item[4]), laid_out[0])
    return [(*item[:4], item is preferred, item[5]) for item in laid_out]
