def route(kind, size, urgent, region, weight, fragile, insured):
    if kind == "a":
        if size > 10:
            if urgent:
                for zone in region:
                    if zone == "north":
                        if weight > 5:
                            return "air-heavy"
                        return "air"
            return "truck"
        elif size > 5:
            return "van"
        return "bike"
    elif kind == "b":
        if fragile and insured:
            return "special"
        if fragile or insured:
            return "careful"
        return "truck" if weight > 20 else "van"
    elif kind == "c":
        while weight > 100:
            weight -= 10
        return "ship" if region else "rail"
    return "unknown"
