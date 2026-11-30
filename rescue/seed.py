MESSAGE = "Hi, this is Juniper Bakery. We have 80 boxes of assorted pastries, ready by 6. Shelf-stable, no refrigeration needed."
REPLY = "Ready at 6 PM. Latest pickup is 6:10 PM."
LOCATIONS = {
    "bakery": {"name": "Juniper Bakery", "x": 46, "y": 53},
    "harbor": {"name": "Harbor Pantry", "x": 70, "y": 30},
    "cedar": {"name": "Cedar Kitchen", "x": 78, "y": 68},
    "west": {"name": "Westside Fridge", "x": 21, "y": 46},
    "depot": {"name": "Volunteer staging", "x": 35, "y": 75},
}
MATRIX = {
    "bakery": {"bakery": 0, "harbor": 12, "cedar": 17, "west": 10, "depot": 8},
    "harbor": {"bakery": 12, "harbor": 0, "cedar": 9, "west": 22, "depot": 20},
    "cedar": {"bakery": 17, "harbor": 9, "cedar": 0, "west": 25, "depot": 16},
    "west": {"bakery": 10, "harbor": 22, "cedar": 25, "west": 0, "depot": 13},
    "depot": {"bakery": 8, "harbor": 20, "cedar": 16, "west": 13, "depot": 0},
}


def new_day():
    return {
        "revision": 0, "now": 1065, "locations": LOCATIONS, "intake": None,
        "recipients": [
            {"id": "harbor", "capacity": 20, "opens": 960, "closes": 1096, "accepts": ["ambient"]},
            {"id": "cedar", "capacity": 40, "opens": 960, "closes": 1120, "accepts": ["ambient"]},
            {"id": "west", "capacity": 20, "opens": 960, "closes": 1094, "accepts": ["ambient", "chilled"]},
        ],
        "drivers": [
            {"id": "maya", "name": "Maya Chen", "vehicle": "Cargo van", "capacity": 60,
             "start": 1065, "end": 1130, "at": "depot", "handles": ["ambient"], "canceled": False},
            {"id": "eli", "name": "Eli Brooks", "vehicle": "Hatchback", "capacity": 20,
             "start": 1065, "end": 1100, "at": "depot", "handles": ["ambient", "chilled"], "canceled": False},
        ],
        "plans": [], "active": None, "pending": None, "job": None,
        "completed": [], "loads": {}, "activity": [],
    }
