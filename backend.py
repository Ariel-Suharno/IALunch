from datetime import datetime, timedelta
import json
import math
import re
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

URL = "https://nutrition.fultonschools.org/MenuCalendar"

MEAL_PRICES = {
    "Student Lunch": "$3.35",
    "Reduced Lunch": "$0.00",
    "Adult Lunch": "$5.25",
    "Extra Milk": "$0.75"
}

CHEF_SELECTION_SALADS = "Chef Selection Salads"
NON_MEAT_MARKERS = (
    "vegetarian",
    "veggie",
    "vegan",
    "plant-based",
    "plant based",
    "meatless",
    "black bean",
    "beyond",
    "impossible",
    "non-meat",
    "non meat",
)
MEAT_TAG_LABELS = {
    tag.casefold(): tag
    for tag in ("Beef", "Chicken", "Turkey", "Pork", "Seafood")
}

CHEF_SELECTION_CATEGORIES = {
    "Chef Selection Hot Sandwich",
    "Chef Selection Crispy Chicken Basket",
    "Chef Selection Bites",
    CHEF_SELECTION_SALADS,
}

FULTON_CHEF_SELECTION_REPLACEMENT_TERMS = {
    "southern breaded thigh": (("breaded", "chicken", "thigh"),),
    "hot sandwich": (("sandwich",), ("burger",), ("hot dog",)),
    "wings": (("wing",),),
    "bites": (("bites",),),
}


def normalize_chef_selection_category(category):
    return " ".join(category.casefold().split())


def is_semester_menu_text(text):
    return "semester" in str(text).casefold()


def get_innovation_html():
    html = urlopen(URL).read().decode("utf-8", errors="ignore")

    viewstate = re.search(
        r'id="__VIEWSTATE" value="([^"]+)"',
        html
    ).group(1)

    eventvalidation = re.search(
        r'id="__EVENTVALIDATION" value="([^"]+)"',
        html
    ).group(1)

    data = {
        "__VIEWSTATE": viewstate,
        "__EVENTVALIDATION": eventvalidation,
        "__EVENTTARGET": "",
        "__EVENTARGUMENT": "",
        "ctl00$MainContent$DdlSites": "7023",
        "ctl00$MainContent$DdlMealPeriod": "Lunch"
    }

    request = Request(
        URL,
        data=urlencode(data).encode(),
        method="POST"
    )

    return urlopen(request).read().decode(
        "utf-8",
        errors="ignore"
    )


def clean(text):
    text = text.replace("*NEW*", "").strip()
    text = re.sub(r",\s*Big Daddy's \(8\)$", "", text).strip()

    if is_semester_menu_text(text):
        return None

    if "$" in text:
        return None

    if "Meal Prices" in text:
        return None

    bad_words = [
        "Menu",
        "Interactive Menus",
        "Rate your Experience",
        "Select School",
        "Select Month",
        "Select Meal Period",
        "FULTON COUNTY SCHOOL NUTRITION",
    ]

    for word in bad_words:
        if word in text:
            return None

    if len(text) < 3:
        return None

    return text


def get_item_allergens(item):
    allergens = []
    for allergen in item.get("allergens", []):
        value = allergen.get("value")
        if value is not True and str(value).casefold() not in {"true", "1", "yes"}:
            continue

        name = allergen.get("name", "").strip()
        if name:
            name = re.sub(r"^[A-Z]{1,3}\s*-\s*(?=processed in )", "", name, flags=re.IGNORECASE)
            if name.casefold().startswith("processed in "):
                name = name[0].upper() + name[1:]
            allergens.append(name)

    return list(dict.fromkeys(
        name for name in allergens
        if name.casefold() != "no major allergens"
    ))


def get_item_calories(item):
    calories = item.get("calories")
    if calories is None:
        calories = next(
            (
                nutrition.get("value", nutrition.get("rawValue"))
                for nutrition in item.get("nutritionals", [])
                if isinstance(nutrition, dict)
                and nutrition.get("name", "").casefold() == "calories"
            ),
            None,
        )

    try:
        calories = float(calories)
    except (TypeError, ValueError):
        return None

    if not math.isfinite(calories) or calories < 0:
        return None
    return int(calories) if calories.is_integer() else calories


def item_flag_is_true(item, flag):
    value = item.get(flag)
    return value is True or str(value).strip().casefold() in {"true", "1", "yes"}


def get_item_dietary_tags(item):
    name = item.get("item_Name", "").strip()
    item_type = item.get("item_Type", "").strip().casefold()
    normalized_name = name.casefold()

    if (
        item_flag_is_true(item, "vegan")
        or "vegan" in item_type
        or "vegan" in normalized_name
    ):
        return ["Vegan"]

    if (
        item_flag_is_true(item, "vegetarian")
        or any(
            marker in normalized_name or marker in item_type
            for marker in NON_MEAT_MARKERS
        )
        or re.search(r"\(\s*v\s*\)\s*$", normalized_name)
    ):
        return ["Vegetarian"]

    return []


def get_item_meat_tags(item):
    name = item.get("item_Name", "").strip()
    item_type = item.get("item_Type", "").strip().casefold()
    normalized_name = name.casefold()
    description = str(item.get("description", "")).casefold()
    meat_fields = ["item_Name", "item_Type", "ingredients"]
    if not any(
        marker in description
        for marker in ("choice of", "options vary", "options include")
    ):
        meat_fields.append("description")
    meat_text = " ".join(
        str(item.get(field, "")).casefold() for field in meat_fields
    )

    vegetarian_or_vegan = any(
        item_flag_is_true(item, flag)
        for flag in ("vegetarian", "vegan")
    )
    if (
        vegetarian_or_vegan
        or re.search(r"\(\s*v\s*\)\s*$", normalized_name)
        or any(
            marker in normalized_name or marker in item_type
            for marker in NON_MEAT_MARKERS
        )
    ):
        return []

    specific_meat_terms = (
        ("beef", "Beef"),
        ("hamburger", "Beef"),
        ("meatball", "Beef"),
        ("meatloaf", "Beef"),
        ("steak", "Beef"),
        ("chicken", "Chicken"),
        ("wing", "Chicken"),
        ("turkey", "Turkey"),
        ("pork", "Pork"),
        ("pepperoni", "Pork"),
        ("ham", "Pork"),
        ("bacon", "Pork"),
        ("sausage", "Pork"),
        ("fish", "Seafood"),
        ("shrimp", "Seafood"),
    )

    tags = []
    if "burger" in normalized_name or "burger" in item_type:
        tags.append("Beef")

    for term, tag in specific_meat_terms:
        if re.search(rf"\b{re.escape(term)}s?\b", meat_text):
            tags.append(tag)

    return list(dict.fromkeys(tags))


def deduplicate_tags(tags):
    unique_tags = []
    seen = set()
    for tag in tags:
        key = str(tag).casefold()
        if key not in seen:
            seen.add(key)
            unique_tags.append(MEAT_TAG_LABELS.get(key, tag))
    return unique_tags


def separate_meat_allergens(allergens):
    remaining_allergens = []
    meat_tags = []
    for allergen in allergens or []:
        inferred_meat_tags = get_item_meat_tags(
            {"item_Name": str(allergen)}
        )
        if inferred_meat_tags:
            meat_tags.extend(inferred_meat_tags)
        else:
            remaining_allergens.append(allergen)
    return remaining_allergens, deduplicate_tags(meat_tags)


def move_leading_continuations(items, is_food_item):
    leading_continuations = []
    ordered_items = []
    found_food = False

    for item in items:
        if not found_food and is_food_item(item):
            name = item.get("item_Name", "").strip().casefold()
            if name.startswith(("w/", "with ")):
                leading_continuations.append(item)
                continue

            ordered_items.append(item)
            ordered_items.extend(leading_continuations)
            leading_continuations.clear()
            found_food = True
        else:
            ordered_items.append(item)

    ordered_items.extend(leading_continuations)
    return ordered_items


def get_fulton_assorted_category(food):
    name = food.casefold()
    if not name.startswith("assorted "):
        return None
    if "fruit" in name:
        return "fruit"
    if "vegetable" in name or "veggie" in name:
        return "vegetable"
    if "juice" in name or "slush" in name:
        return "juice"
    return None


# Automatically selects the current week's menu.
def get_current_week_menu():
    html = get_innovation_html()
    text = re.sub(r"<[^>]+>", "\n", html)

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    #today = datetime.now() + timedelta(days=21)
    today = datetime.now()
    monday = today - timedelta(days=today.weekday())
    week_headers = []
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    for index in range(5):
        day = monday + timedelta(days=index)
        week_headers.append(f"{day_names[index]} {day.day}")

    start_index = None
    monday_header = week_headers[0]

    for index, menu_line in enumerate(lines):
        if menu_line == monday_header:
            start_index = index
            break

    if start_index is None:
        return {
            "Error": [
                f"Could not locate week beginning {week_headers[0]}"
            ]
        }

    menu = {}
    current_day = None
    pending_continuations = []

    for line in lines[start_index:]:
        if line in week_headers:
            if current_day and pending_continuations:
                menu[current_day].extend(pending_continuations)
                pending_continuations.clear()
            current_day = line
            menu[current_day] = []
            continue

        if current_day and line.casefold().startswith((
            "due to supply chain issues",
            "student meal prices for",
        )):
            break

        is_day_header = re.fullmatch(
            r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) \d{1,2}",
            line
        )
        if current_day and is_day_header and line not in week_headers:
            break

        item = clean(line)

        if item:
            if item.casefold().startswith(("w/", "with ")):
                if menu[current_day]:
                    menu[current_day][-1] += " " + item
                else:
                    pending_continuations.append(item)
            else:
                menu[current_day].append(item)
                if pending_continuations:
                    menu[current_day][-1] += " " + " ".join(
                        pending_continuations
                    )
                    pending_continuations.clear()

    if current_day and pending_continuations:
        menu[current_day].extend(pending_continuations)

    return menu


def get_mealviewer_week_menu():
    #today = datetime.now() + timedelta(days=21)
    today = datetime.now()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    start_date = monday.strftime("%m-%d-%Y")
    end_date = sunday.strftime("%m-%d-%Y")
    url = (
        "https://api.mealviewer.com/api/v4/school/"
        f"InnovationAcademyHigh/{start_date}/{end_date}/1"
    )
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"}
    )

    try:
        with urlopen(request, timeout=20) as response:
            data = json.load(response)
    except (URLError, TimeoutError, json.JSONDecodeError):
        return {"Error": ["MealViewer menu is currently unavailable."]}

    menu = {}
    for schedule in data.get("menuSchedules", []):
        date_info = schedule.get("dateInformation", {})
        date = datetime.strptime(date_info["dateFull"][:10], "%Y-%m-%d")
        if date.weekday() > 4:
            continue

        foods = []
        snacks = []
        allergens_by_food = {}
        dietary_by_food = {}
        calories_by_food = {}
        cold_meals = set()
        food_categories = set()
        chef_selections = {
            category: [] for category in CHEF_SELECTION_CATEGORIES
        }
        chef_selection_categories = {
            normalize_chef_selection_category(category): category
            for category in chef_selections
        }
        seen = set()
        for block in schedule.get("menuBlocks", []):
            block_name = block.get("blockName", "").casefold()
            if block_name not in {"lunch", "a la carte"}:
                continue
            is_snack = block_name == "a la carte"

            for line in block.get("cafeteriaLineList", {}).get("data", []):
                items = line.get("foodItemList", {}).get("data", [])
                if all(
                    isinstance(item.get("item_Order_Id"), (int, float))
                    for item in items
                ):
                    items = sorted(items, key=lambda item: item["item_Order_Id"])
                items = move_leading_continuations(
                    items,
                    lambda item: (
                        bool(item.get("item_Name", "").strip())
                        and item.get("item_Type", "").strip().casefold()
                        != "condiments"
                        and item.get("mvS_Visible", True)
                    ),
                )
                previous_food = None
                for item in items:
                    name = item.get("item_Name", "").strip()
                    item_type = item.get("item_Type", "").strip().lower()
                    if (
                        name
                        and not is_semester_menu_text(name)
                        and item_type != "condiments"
                        and item.get("mvS_Visible", True)
                    ):
                        if "juice" in item_type:
                            food_categories.add("juice")
                        elif "vegetable" in item_type:
                            food_categories.add("vegetable")
                        elif "fruit" in item_type:
                            food_categories.add("fruit")
                        category = item.get("item_Type", "").strip()
                        category_key = chef_selection_categories.get(
                            normalize_chef_selection_category(category)
                        )
                        category_items = chef_selections.get(category_key)
                        item_allergens, allergen_meat_tags = (
                            separate_meat_allergens(get_item_allergens(item))
                        )
                        item_calories = get_item_calories(item)
                        item_dietary_tags = get_item_dietary_tags(item)
                        item_meat_tags = get_item_meat_tags(item)
                        combined_tags = deduplicate_tags(
                            item_dietary_tags
                            + item_meat_tags
                            + allergen_meat_tags
                        )
                        if name.lower().startswith(("w/", "with ")):
                            if previous_food:
                                foods[-1] += " " + name
                                combined_food = foods[-1]
                                previous_calories = calories_by_food.pop(
                                    previous_food,
                                    None,
                                )
                                if (
                                    previous_calories is not None
                                    and item_calories is not None
                                ):
                                    calories_by_food[combined_food] = (
                                        previous_calories + item_calories
                                    )
                                if previous_food in cold_meals:
                                    cold_meals.remove(previous_food)
                                    cold_meals.add(combined_food)
                                allergens_by_food[combined_food] = list(
                                    dict.fromkeys(
                                        allergens_by_food.pop(previous_food, [])
                                        + item_allergens
                                    )
                                )
                                dietary_by_food[combined_food] = list(
                                    dict.fromkeys(
                                        dietary_by_food.pop(previous_food, [])
                                        + combined_tags
                                    )
                                )
                                if (
                                    category_items
                                    and category_items[-1] == previous_food
                                ):
                                    category_items[-1] = combined_food
                                elif category_items is not None:
                                    category_items.append(name)
                                if is_snack:
                                    if previous_food in snacks:
                                        snacks[snacks.index(previous_food)] = combined_food
                                    elif combined_food not in snacks:
                                        snacks.append(combined_food)
                                previous_food = combined_food
                            else:
                                foods.append(name)
                                allergens_by_food[name] = item_allergens
                                if item_type == "fresh deli subs":
                                    cold_meals.add(name)
                                if item_calories is not None:
                                    calories_by_food[name] = item_calories
                                if category_items is not None:
                                    category_items.append(name)
                                if is_snack and name not in snacks:
                                    snacks.append(name)
                                previous_food = name
                        else:
                            if name in seen:
                                if item_type == "fresh deli subs":
                                    cold_meals.add(name)
                                if item_calories is not None:
                                    calories_by_food.setdefault(
                                        name,
                                        item_calories,
                                    )
                                allergens_by_food[name] = list(
                                    dict.fromkeys(
                                        allergens_by_food.get(name, [])
                                        + item_allergens
                                    )
                                )
                                dietary_by_food[name] = list(
                                    dict.fromkeys(
                                        dietary_by_food.get(name, [])
                                        + combined_tags
                                    )
                                )
                                if is_snack and name not in snacks:
                                    snacks.append(name)
                                previous_food = name
                                continue
                            foods.append(name)
                            allergens_by_food[name] = item_allergens
                            if item_type == "fresh deli subs":
                                cold_meals.add(name)
                            if item_calories is not None:
                                calories_by_food[name] = item_calories
                            if combined_tags:
                                dietary_by_food[name] = combined_tags
                            if category_items is not None:
                                category_items.append(name)
                            if is_snack:
                                snacks.append(name)
                            seen.add(name)
                            previous_food = name

        menu[f"{date.strftime('%A')} {date.day}"] = {
            "foods": foods,
            "snacks": snacks,
            "food_categories": sorted(food_categories),
            "chef_selections": chef_selections,
            "line_overrides": {
                food: "Lettuce Chop It"
                for food in chef_selections[CHEF_SELECTION_SALADS]
            },
            "allergens": allergens_by_food,
            "dietary": dietary_by_food,
            "calories": calories_by_food,
            "cold_meals": [
                food for food in foods if food in cold_meals
            ],
        }

    return menu


def merge_week_menus(fulton_menu, mealviewer_menu):
    if fulton_menu.get("Error"):
        if mealviewer_menu and not mealviewer_menu.get("Error"):
            return {
                day: {
                    "foods": details["foods"],
                    "snacks": details.get("snacks", []),
                    "allergens": details.get("allergens", {}),
                    "dietary": details.get("dietary", {}),
                    "calories": details.get("calories", {}),
                    "cold_meals": details.get("cold_meals", []),
                    "line_overrides": details.get("line_overrides", {}),
                }
                for day, details in mealviewer_menu.items()
            }
        return fulton_menu

    if mealviewer_menu.get("Error"):
        mealviewer_menu = {}

    merged_menu = {}
    days = list(fulton_menu)
    days.extend(day for day in mealviewer_menu if day not in fulton_menu)

    for day in days:
        fulton_foods = fulton_menu.get(day, [])
        mealviewer_data = mealviewer_menu.get(day, {})
        if isinstance(mealviewer_data, dict):
            mealviewer_foods = mealviewer_data.get("foods", [])
            chef_selections = mealviewer_data.get("chef_selections", {})
            allergens_by_food = mealviewer_data.get("allergens", {})
            dietary_by_food = mealviewer_data.get("dietary", {})
            calories_by_food = mealviewer_data.get("calories", {})
            cold_meals = set(mealviewer_data.get("cold_meals", []))
            snack_foods = set(mealviewer_data.get("snacks", []))
            mealviewer_categories = set(
                mealviewer_data.get("food_categories", [])
            )
        else:
            mealviewer_foods = []
            chef_selections = {}
            allergens_by_food = {}
            dietary_by_food = {}
            calories_by_food = {}
            cold_meals = set()
            snack_foods = set()
            mealviewer_categories = set()

        chef_selection_lookup = {
            normalize_chef_selection_category(category): items
            for category, items in chef_selections.items()
        }

        def normalize(food):
            food = re.sub(r"\s*\([^)]*\)", "", food.casefold())
            food = re.sub(r"\s+w/\s+.*$", "", food)
            food = re.sub(r"\s+with\s+.*$", "", food)
            return re.sub(r"[^a-z0-9]", "", food)

        mealviewer_foods_by_key = {}
        for mealviewer_food in mealviewer_foods:
            mealviewer_foods_by_key.setdefault(
                normalize(mealviewer_food),
                [],
            ).append(mealviewer_food)
        chef_salad_keys = {
            normalize(food)
            for food in chef_selections.get(CHEF_SELECTION_SALADS, [])
        }
        merged_foods = []
        merged_allergens = {}
        merged_dietary = {}
        merged_calories = {}
        merged_cold_meals = set()
        merged_snacks = []
        seen = {}

        def add_food(
            food,
            allergens=None,
            has_allergen_data=False,
            dietary_tags=None,
            is_snack=False,
            calories=None,
            is_cold_meal=False,
        ):
            if is_semester_menu_text(food):
                return

            allergens, allergen_meat_tags = separate_meat_allergens(allergens)
            dietary_tags = deduplicate_tags(
                (dietary_tags or []) + allergen_meat_tags
            )

            key = normalize(food)
            if not key:
                return

            if key in seen:
                existing_food = seen[key]
                if len(food) < len(existing_food):
                    index = merged_foods.index(existing_food)
                    merged_foods[index] = food
                    seen[key] = food
                    for metadata in (
                        merged_allergens,
                        merged_dietary,
                        merged_calories,
                    ):
                        if existing_food in metadata:
                            metadata[food] = metadata.pop(existing_food)
                    if existing_food in merged_cold_meals:
                        merged_cold_meals.remove(existing_food)
                        merged_cold_meals.add(food)
                    if existing_food in merged_snacks:
                        merged_snacks[merged_snacks.index(existing_food)] = food
                    existing_food = food
                if is_snack and existing_food not in merged_snacks:
                    merged_snacks.append(existing_food)
                if has_allergen_data:
                    merged_allergens[existing_food] = list(
                        dict.fromkeys(
                            merged_allergens.get(existing_food, [])
                            + (allergens or [])
                        )
                    )
                if dietary_tags:
                    merged_dietary[existing_food] = list(
                        dict.fromkeys(
                            merged_dietary.get(existing_food, []) + dietary_tags
                        )
                    )
                if calories is not None:
                    merged_calories.setdefault(existing_food, calories)
                if is_cold_meal:
                    merged_cold_meals.add(existing_food)
                return

            merged_foods.append(food)
            seen[key] = food
            if is_snack:
                merged_snacks.append(food)
            if has_allergen_data:
                merged_allergens[food] = list(allergens or [])
            if dietary_tags:
                merged_dietary[food] = list(dict.fromkeys(dietary_tags))
            if calories is not None:
                merged_calories[food] = calories
            if is_cold_meal:
                merged_cold_meals.add(food)

        for food in fulton_foods:
            fallback_category = get_fulton_assorted_category(food)
            if (
                fallback_category
                and fallback_category in mealviewer_categories
            ):
                continue
            category = normalize_chef_selection_category(food)
            replacements = chef_selection_lookup.get(category, [])
            if not replacements and category.startswith("chef selection "):
                selection_label = re.split(
                    r"\s+(?:w/|with)\s+",
                    category,
                    maxsplit=1,
                )[0]
                selection_name = selection_label[len("chef selection "):]
                replacement_terms = (
                    FULTON_CHEF_SELECTION_REPLACEMENT_TERMS.get(selection_name)
                )
                if replacement_terms:
                    replacements = [
                        item
                        for item in mealviewer_foods
                        if item not in snack_foods
                        and any(
                            all(term in item.casefold() for term in terms)
                            for terms in replacement_terms
                        )
                    ]
            if replacements:
                for replacement in replacements:
                    add_food(
                        replacement,
                        allergens_by_food.get(replacement),
                        replacement in allergens_by_food,
                        dietary_by_food.get(replacement),
                        calories=calories_by_food.get(replacement),
                        is_cold_meal=replacement in cold_meals,
                    )
            else:
                matched_foods = mealviewer_foods_by_key.get(
                    normalize(food),
                    [],
                )
                matched_tags = {
                    tag.casefold()
                    for matched_food in matched_foods
                    for tag in dietary_by_food.get(matched_food, [])
                }
                dietary_tags = (
                    []
                    if matched_tags.intersection({"vegetarian", "vegan"})
                    else get_item_meat_tags({"item_Name": food})
                )

                component_match = re.search(
                    r"\s+(?:w/|with)\s+(.+)$",
                    food,
                    flags=re.IGNORECASE,
                )
                component_foods = (
                    mealviewer_foods_by_key.get(
                        normalize(component_match.group(1)),
                        [],
                    )
                    if component_match
                    else []
                )
                component_allergens = []
                component_dietary_tags = []
                has_component_allergen_data = False
                for component_food in component_foods:
                    if component_food in allergens_by_food:
                        has_component_allergen_data = True
                        component_allergens.extend(
                            allergens_by_food[component_food]
                        )
                    component_dietary_tags.extend(
                        dietary_by_food.get(component_food, [])
                    )

                add_food(
                    food,
                    allergens=component_allergens,
                    has_allergen_data=has_component_allergen_data,
                    dietary_tags=list(
                        dict.fromkeys(dietary_tags + component_dietary_tags)
                    ),
                )

        for food in mealviewer_foods:
            add_food(
                food,
                allergens_by_food.get(food),
                food in allergens_by_food,
                dietary_by_food.get(food),
                food in snack_foods,
                calories_by_food.get(food),
                food in cold_meals,
            )

        merged_menu[day] = {
            "foods": merged_foods,
            "snacks": merged_snacks,
            "line_overrides": {
                food: "Lettuce Chop It"
                for food in merged_foods
                if normalize(food) in chef_salad_keys
            },
            "allergens": merged_allergens,
            "dietary": merged_dietary,
            "calories": merged_calories,
            "cold_meals": [
                food for food in merged_foods if food in merged_cold_meals
            ],
            "allergen_data_unavailable": bool(fulton_foods) and not any(
                food not in snack_foods for food in mealviewer_foods
            ),
        }

    return merged_menu


def get_line(food):
    food = food.casefold()
    if "waffle" in food:
        return "Hot Spot"

    food = re.split(r"\s+(?:w/|with)\s+", food, maxsplit=1)[0]

    if "baked beans" in food:
        return "Sides"

    academy_eats = [
        "nacho",
        "teriyaki",
        "tangerine",
        "sriracha",
        "general",
        "rice",
        "sichuan",
        "chow mein"
    ]

    hot_spot = [
        "pizza",
        "wings",
        "breaded",
        "pasta",
        "bbq",
        "wild mikes",
        "parmesan",
        "boil",
        "waffle",
        "roll",
        "bake",
        "ranch",
        "mac",
        "chipotle bites",
        "chipotle chicken",
        "shrimp",
        "jerk chicken topper",
        "gyros",
        "stuffing",
        "roasted turkey",
        "chicken gravy"
    ]

    go_gourmet = [
        "hamburger",
        "cheeseburger",
        "basket",
        "sandwich",
        "hot dog",
        "corndog",
        "chef selection bites",
        "chicken bites",
        "popcorn chicken",
        "nashville hot chicken nuggets",
        "chicken tenders",
        "tenders",
        "breadstick"
    ]

    chop_it = [
        "chef salad",
    ]

    sides = [
        "tater",
        "assorted",
        "bean",
        "fries",
        "corn",
        "steamed",
        "salad",
        "slushies",
        "mashed",
        "carrot",
        "tomatoes",
        "cucumber",
        "edamame",
        "cauliflower",
        "juice",
        "cubes",
        "applesauce",
        "frozen",
        "fruit",
        "tidbits",
        "frost",
        "peaches",
        "squash",
        "potatoes",
        "peach",
        "oranges",
        "apple"
    ]

    snacks = [
        "cookie",
        "ice cream",
        "popcorn",
        "chips",
        "soda",
        "diet",
        "dole whip"
    ]

    if any(word in food for word in academy_eats):
        return "Academy Eats"

    if any(word in food for word in go_gourmet):
        return "Go Go Gourmet"

    if any(word in food for word in hot_spot):
        return "Hot Spot"

    if any(word in food for word in chop_it):
        return "Lettuce Chop It"

    if any(word in food for word in sides):
        return "Sides"

    if any(word in food for word in snacks):
        return "Snacks"

    return "Other"


def is_menu_metadata(food):
    ignore_words = ("milk", "breakfast", "lunch", "adult", "reduced")
    text = food.casefold()
    return any(word in text for word in ignore_words)


def school_is_out(foods):
    return sum(not is_menu_metadata(food) for food in foods) <= 1


def get_school_closure_reason(foods):
    if not school_is_out(foods):
        return None

    for food in foods:
        if not is_menu_metadata(food):
            return food.strip() or None

    return None
