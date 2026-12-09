import io
import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import backend
from app import render_filter_options, render_menu, render_menu_item, render_page


class MenuSourceCardTests(unittest.TestCase):
    def test_menu_sources_tab_links_to_both_menus_and_summarizes_their_data(self):
        rendered = render_page({})

        self.assertLess(
            rendered.index("Meal Prices"),
            rendered.index("Menu Sources"),
        )
        self.assertLess(
            rendered.index("Menu Sources"),
            rendered.index("Special Dietary Accommodations"),
        )
        self.assertIn('id="menuSourcesPanel"', rendered)
        self.assertIn(
            'href="https://nutrition.fultonschools.org/MenuCalendar"',
            rendered,
        )
        self.assertIn(
            "Main source for daily lunch offerings and school-closure notes.",
            rendered,
        )
        self.assertIn(
            'href="https://schools.mealviewer.com/school/InnovationAcademyHigh"',
            rendered,
        )
        self.assertIn(
            "Adds available allergen and dietary details, snacks, and nutrition information.",
            rendered,
        )


class MenuDateRenderingTests(unittest.TestCase):
    def test_weekday_dates_use_their_actual_month_across_month_boundaries(self):
        test_weeks = (
            (
                datetime(2026, 12, 2),
                ("Nov 30", "Dec 1", "Dec 2", "Dec 3", "Dec 4"),
            ),
            (
                datetime(2026, 3, 1),
                ("Feb 23", "Feb 24", "Feb 25", "Feb 26", "Feb 27"),
            ),
            (
                datetime(2027, 1, 1),
                ("Dec 28", "Dec 29", "Dec 30", "Dec 31", "Jan 1"),
            ),
        )
        weekdays = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")

        for today, expected_dates in test_weeks:
            with self.subTest(today=today), patch("app.datetime") as app_datetime:
                app_datetime.now.return_value = today
                monday = today - timedelta(days=today.weekday())
                menu = {
                    f"{weekday} {(monday + timedelta(days=index)).day}": []
                    for index, weekday in enumerate(weekdays)
                }

                rendered = render_menu(menu)

                for weekday, expected_date in zip(weekdays, expected_dates):
                    self.assertIn(
                        f"<h2>{weekday} ({expected_date})</h2>",
                        rendered,
                    )


class UnavailableAllergenTooltipTests(unittest.TestCase):
    def test_unavailable_icon_has_hover_and_focus_tooltip(self):
        rendered = render_menu_item("Menu item", {}, {}, {})

        self.assertIn(
            'aria-label="Allergen information unavailable" '
            'aria-disabled="true" aria-describedby="item-info-',
            rendered,
        )
        self.assertIn(
            'role="tooltip" hidden><p>No allergen information available.</p>',
            rendered,
        )


class SideCategoryRenderingTests(unittest.TestCase):
    def test_sides_are_grouped_as_vegetables_fruits_and_juice(self):
        rendered = render_menu(
            {
                "Monday 30": {
                    "foods": [
                        "Steamed Broccoli",
                        "Baked Beans",
                        "Carrot",
                        "Cucumber",
                        "Cherry Tomatoes",
                        "Assorted Fruit",
                        "Peaches",
                        "Apple Juice",
                        "Fruit Punch",
                        "20oz Coke",
                        "Topo Chico Mineral Water",
                        "Topo Chico Sabores",
                    ],
                    "snacks": [
                        "20oz Coke",
                        "Topo Chico Mineral Water",
                        "Topo Chico Sabores",
                    ],
                }
            }
        )

        sides_html = rendered.split("<h3>Sides</h3>", 1)[1]
        vegetables_html = sides_html.split(
            '<h4 class="category-group-title">Vegetables</h4>', 1
        )[1].split('<h4 class="category-group-title">Fruits</h4>', 1)[0]
        fruits_html = sides_html.split(
            '<h4 class="category-group-title">Fruits</h4>', 1
        )[1].split('<h4 class="category-group-title">Juice</h4>', 1)[0]
        juice_html = sides_html.split(
            '<h4 class="category-group-title">Juice</h4>', 1
        )[1]

        self.assertIn("Steamed Broccoli", vegetables_html)
        self.assertIn("Baked Beans", vegetables_html)
        self.assertIn("Carrot", vegetables_html)
        self.assertIn("Cucumber", vegetables_html)
        self.assertIn("Cherry Tomatoes", vegetables_html)
        self.assertIn("Assorted Fruit", fruits_html)
        self.assertIn("Peaches", fruits_html)
        self.assertIn("Apple Juice", juice_html)
        self.assertIn("Fruit Punch", juice_html)
        self.assertIn('<h4 class="category-group-title">Drinks</h4>', rendered)
        self.assertIn("20oz Coke", rendered)
        drinks_html = rendered.split(
            '<h4 class="category-group-title">Drinks</h4>', 1
        )[1].split("</ul>", 1)[0]
        self.assertIn("Topo Chico Mineral Water", drinks_html)
        self.assertIn("Topo Chico Sabores", drinks_html)


class FilterTagNormalizationTests(unittest.TestCase):
    def test_filter_panel_offers_include_and_exclude_options(self):
        rendered = render_page(
            {
                "Monday 1": {
                    "foods": ["Chicken Wings", "Pork Sausage"],
                    "dietary": {
                        "Chicken Wings": ["Chicken"],
                        "Pork Sausage": ["Pork"],
                    },
                }
            }
        )

        self.assertEqual(rendered.count('<details class="filter-dropdown">'), 2)
        self.assertIn("<summary>Include ingredients</summary>", rendered)
        self.assertIn("<summary>Exclude ingredients</summary>", rendered)
        self.assertIn(
            "<legend>Include items containing any of</legend>",
            rendered,
        )
        self.assertIn(
            '<input type="checkbox" class="ingredient-include-filter" '
            'onchange="applyIngredientFilters()" value="chicken">',
            rendered,
        )
        self.assertIn(
            "<legend>Exclude items containing any of</legend>",
            rendered,
        )
        self.assertIn(
            '<input type="checkbox" class="ingredient-filter" '
            'onchange="applyIngredientFilters()" value="pork">',
            rendered,
        )

    def test_equivalent_allergen_names_share_one_filter_value(self):
        menu = {
            "Monday 1": {
                "foods": ["Egg Roll", "Waffle"],
                "allergens": {
                    "Egg Roll": ["Eggs"],
                    "Waffle": ["Egg"],
                },
                "dietary": {"Egg Roll": ["Chicken"]},
            }
        }

        rendered_filters = render_filter_options(menu)
        rendered_menu = render_menu(menu)

        self.assertEqual(rendered_filters.count('value="egg"'), 1)
        self.assertIn('data-tags="[&quot;egg&quot;, &quot;chicken&quot;]"', rendered_menu)


class YearBoundaryScraperTests(unittest.TestCase):
    def test_scrapers_handle_empty_menus_during_week_crossing_into_2027(self):
        class JanOneDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2027, 1, 1)

        fulton_html = (
            "<div>Monday 28</div>"
            "<div>Tuesday 29</div>"
            "<div>Wednesday 30</div>"
            "<div>Thursday 31</div>"
            "<div>Friday 1</div>"
        )
        mealviewer_response = io.BytesIO(
            json.dumps({"menuSchedules": []}).encode()
        )

        with (
            patch("backend.datetime", JanOneDateTime),
            patch("backend.get_innovation_html", return_value=fulton_html),
        ):
            fulton_menu = backend.get_current_week_menu()

        with (
            patch("backend.datetime", JanOneDateTime),
            patch("backend.urlopen", return_value=mealviewer_response) as urlopen,
        ):
            mealviewer_menu = backend.get_mealviewer_week_menu()

        self.assertEqual(
            fulton_menu,
            {
                "Monday 28": [],
                "Tuesday 29": [],
                "Wednesday 30": [],
                "Thursday 31": [],
                "Friday 1": [],
            },
        )
        request = urlopen.call_args.args[0]
        self.assertIn("/12-28-2026/01-03-2027/1", request.full_url)
        self.assertEqual(mealviewer_menu, {})

        merged = backend.merge_week_menus(fulton_menu, mealviewer_menu)
        self.assertEqual(
            list(merged),
            ["Monday 28", "Tuesday 29", "Wednesday 30", "Thursday 31", "Friday 1"],
        )
        self.assertTrue(
            all(day["foods"] == [] for day in merged.values())
        )


class SemesterItemFilterTests(unittest.TestCase):
    def test_clean_rejects_semester_text_case_insensitively(self):
        self.assertIsNone(
            backend.clean("Last Day of the First Semester")
        )
        self.assertIsNone(
            backend.clean("SEMESTER EXAM SCHEDULE")
        )

    def test_merge_filters_semester_items_from_both_menu_sources(self):
        merged = backend.merge_week_menus(
            {
                "Thursday 18": [
                    "Last Day of the First Semester",
                    "Cheese Pizza",
                ]
            },
            {
                "Thursday 18": {
                    "foods": [
                        "Spring Semester Assembly",
                        "Chicken Sandwich",
                    ],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertEqual(
            merged["Thursday 18"]["foods"],
            ["Cheese Pizza", "Chicken Sandwich"],
        )


class ChefSelectionReplacementTests(unittest.TestCase):
    def test_breadstick_continuations_are_not_added_as_standalone_items(self):
        merged = backend.merge_week_menus(
            {
                "Tuesday 8": [
                    "Chef Selection Crispy Chicken Basket",
                    "Chef Selection Hot Sandwich",
                ]
            },
            {
                "Tuesday 8": {
                    "foods": [
                        "w/ Whole Grain Breadstick",
                        "Chicken Nuggets",
                        "Chicken Gyros",
                        "Chicken Gyros w/ Whole Grain Breadstick",
                    ],
                    "snacks": [],
                    "chef_selections": {
                        "Chef Selection Crispy Chicken Basket": [
                            "w/ Whole Grain Breadstick",
                            "Chicken Nuggets",
                        ],
                        "Chef Selection Hot Sandwich": ["Chicken Gyros"],
                    },
                }
            },
        )

        self.assertNotIn("w/ Whole Grain Breadstick", merged["Tuesday 8"]["foods"])
        self.assertIn("Chicken Nuggets", merged["Tuesday 8"]["foods"])
        self.assertIn(
            "Chicken Gyros w/ Whole Grain Breadstick",
            merged["Tuesday 8"]["foods"],
        )

    def test_fulton_crispy_chicken_basket_is_replaced_by_chicken_nuggets(self):
        merged = backend.merge_week_menus(
            {"Thursday 19": ["Chef Selection Crispy Chicken Basket"]},
            {
                "Thursday 19": {
                    "foods": ["Crispy Chicken Nuggets"],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertEqual(
            merged["Thursday 19"]["foods"],
            ["Crispy Chicken Nuggets"],
        )

    def test_fulton_bites_selection_is_replaced_by_chipotle_chicken_bites(self):
        merged = backend.merge_week_menus(
            {"Tuesday 9": ["Chef Selection Bites"]},
            {
                "Tuesday 9": {
                    "foods": ["Chipotle Chicken Bites"],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertEqual(
            merged["Tuesday 9"]["foods"],
            ["Chipotle Chicken Bites"],
        )

    def test_mealviewer_category_matching_ignores_case(self):
        monday = datetime.now() - timedelta(days=datetime.now().weekday())
        response_data = {
            "menuSchedules": [
                {
                    "dateInformation": {
                        "dateFull": monday.strftime("%Y-%m-%dT00:00:00")
                    },
                    "menuBlocks": [
                        {
                            "blockName": "Lunch",
                            "cafeteriaLineList": {
                                "data": [
                                    {
                                        "foodItemList": {
                                            "data": [
                                                {
                                                    "item_Order_Id": 1,
                                                    "item_Name": "Bacon Cheeseburger",
                                                    "item_Type": "Chef selection Hot sandwich",
                                                    "mvS_Visible": True,
                                                }
                                            ]
                                        }
                                    }
                                ]
                            },
                        }
                    ],
                }
            ]
        }

        with patch(
            "backend.urlopen",
            return_value=io.BytesIO(json.dumps(response_data).encode()),
        ):
            menu = backend.get_mealviewer_week_menu()

        day = f"{monday.strftime('%A')} {monday.day}"
        self.assertEqual(
            menu[day]["chef_selections"]["Chef Selection Hot Sandwich"],
            ["Bacon Cheeseburger"],
        )

    def test_fulton_chef_selection_labels_are_replaced_by_mealviewer_foods(self):
        merged = backend.merge_week_menus(
            {
                "Thursday 19": [
                    "Chef Selection Southern Breaded Thigh w/ Whole Grain Breadstick",
                    "Chef Selection Hot Sandwich",
                ]
            },
            {
                "Thursday 19": {
                    "foods": [
                        "Lemon Pepper Breaded Chicken Thigh w/ Whole Grain Breadstick",
                        "Bacon Cheeseburger",
                    ],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertEqual(
            merged["Thursday 19"]["foods"],
            [
                "Lemon Pepper Breaded Chicken Thigh w/ Whole Grain Breadstick",
                "Bacon Cheeseburger",
            ],
        )

    def test_fulton_chef_selection_wings_use_mealviewer_wing_flavors(self):
        merged = backend.merge_week_menus(
            {"Thursday 19": ["Chef Selection Wings"]},
            {
                "Thursday 19": {
                    "foods": ["Buffalo Wings", "Oven Roasted Wings"],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertEqual(
            merged["Thursday 19"]["foods"],
            ["Buffalo Wings", "Oven Roasted Wings"],
        )

    def test_wings_selection_is_kept_when_mealviewer_has_no_wing_items(self):
        merged = backend.merge_week_menus(
            {"Thursday 19": ["Chef Selection Wings"]},
            {
                "Thursday 19": {
                    "foods": ["Steamed Rice"],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertIn(
            "Chef Selection Wings",
            merged["Thursday 19"]["foods"],
        )

    def test_unmatched_fulton_chef_selection_is_kept_as_fallback(self):
        merged = backend.merge_week_menus(
            {"Thursday 19": ["Chef Selection Southern Breaded Thigh"]},
            {
                "Thursday 19": {
                    "foods": ["Meat Lovers Pizza"],
                    "snacks": [],
                    "chef_selections": {},
                }
            },
        )

        self.assertIn(
            "Chef Selection Southern Breaded Thigh",
            merged["Thursday 19"]["foods"],
        )


class MeatTagTests(unittest.TestCase):
    def test_philly_beef_sub_ignores_rotating_selection_description(self):
        self.assertEqual(
            backend.get_item_meat_tags(
                {
                    "item_Name": "Philly Beef Sub Sandwich",
                    "item_Type": "Chef Selection Hot Sandwich",
                    "description": (
                        "A rotating selection of student favorite hot "
                        "sandwiches. Options include: Hamburger, "
                        "Cheeseburger, Veggie Burger, Hotdog, Chicken Filet, "
                        "Mushroom Burger, Philly Sub or Spicy Chicken Filet."
                    ),
                }
            ),
            ["Beef"],
        )

    def test_hamburger_does_not_match_the_pork_term_ham(self):
        self.assertEqual(
            backend.get_item_meat_tags({"item_Name": "Hamburger"}),
            ["Beef"],
        )

    def test_shared_deli_choice_description_does_not_add_other_meats(self):
        description = (
            "Chef's selection choice of a Turkey & Cheese Sub, "
            "Black Forest Chicken & Cheese Sub, or Garden Sub. "
            "Options vary daily."
        )

        self.assertEqual(
            backend.get_item_meat_tags(
                {
                    "item_Name": "Deli Line Turkey & Cheese Sub",
                    "item_Type": "Fresh Deli Subs",
                    "description": description,
                }
            ),
            ["Turkey"],
        )
        self.assertEqual(
            backend.get_item_meat_tags(
                {
                    "item_Name": "Deli Black Forest Chicken & Cheese Sub",
                    "item_Type": "Fresh Deli Subs",
                    "description": description,
                }
            ),
            ["Chicken"],
        )

    def test_mealviewer_turkey_allergen_becomes_bbq_texas_fries_meat_tag(self):
        monday = datetime.now() - timedelta(days=datetime.now().weekday())
        response_data = {
            "menuSchedules": [
                {
                    "dateInformation": {
                        "dateFull": monday.strftime("%Y-%m-%dT00:00:00")
                    },
                    "menuBlocks": [
                        {
                            "blockName": "Lunch",
                            "cafeteriaLineList": {
                                "data": [
                                    {
                                        "foodItemList": {
                                            "data": [
                                                {
                                                    "item_Name": "BBQ Texas Fries",
                                                    "item_Type": "Entree",
                                                    "description": (
                                                        "Fries topped with savory "
                                                        "turkey BBQ and queso blanco."
                                                    ),
                                                    "mvS_Visible": True,
                                                    "allergens": [
                                                        {
                                                            "name": "Milk",
                                                            "value": True,
                                                        },
                                                        {
                                                            "name": "Soybean oil",
                                                            "value": True,
                                                        },
                                                    ],
                                                }
                                            ]
                                        }
                                    }
                                ]
                            },
                        }
                    ],
                }
            ]
        }

        with patch(
            "backend.urlopen",
            return_value=io.BytesIO(json.dumps(response_data).encode()),
        ):
            mealviewer_menu = backend.get_mealviewer_week_menu()

        day = f"{monday.strftime('%A')} {monday.day}"
        merged = backend.merge_week_menus(
            {day: ["BBQ Texas Fries", "Cheese Pizza"]},
            mealviewer_menu,
        )

        self.assertEqual(
            merged[day]["allergens"]["BBQ Texas Fries"],
            ["Milk", "Soybean oil"],
        )
        self.assertEqual(merged[day]["dietary"]["BBQ Texas Fries"], ["Turkey"])
        rendered = render_menu(merged)
        self.assertIn(
            '<div class="item-meat-tags">'
            '<span class="badge allergen allergen-turkey">Turkey</span></div>',
            rendered,
        )

    def test_meat_allergen_and_inferred_meat_tag_are_not_duplicated(self):
        merged = backend.merge_week_menus(
            {"Monday 1": ["Chicken Wings"]},
            {
                "Monday 1": {
                    "foods": ["Chicken Wings"],
                    "snacks": [],
                    "allergens": {"Chicken Wings": ["Chicken", "Egg"]},
                    "dietary": {"Chicken Wings": ["Chicken"]},
                }
            },
        )

        self.assertEqual(
            merged["Monday 1"]["allergens"]["Chicken Wings"],
            ["Egg"],
        )
        self.assertEqual(
            merged["Monday 1"]["dietary"]["Chicken Wings"],
            ["Chicken"],
        )

    def test_composite_fulton_food_gets_tags_from_both_mealviewer_components(self):
        merged = backend.merge_week_menus(
            {"Monday 1": ["Chicken Tenders w/ Belgian Waffle", "Cheese Pizza"]},
            {
                "Monday 1": {
                    "foods": ["Belgian Waffle", "Cheese Pizza"],
                    "snacks": [],
                    "allergens": {
                        "Belgian Waffle": ["Egg"],
                        "Cheese Pizza": [],
                    },
                    "dietary": {},
                    "chef_selections": {},
                }
            },
        )
        composite_food = "Chicken Tenders w/ Belgian Waffle"

        self.assertIn("Chicken", merged["Monday 1"]["dietary"][composite_food])
        self.assertIn("Egg", merged["Monday 1"]["allergens"][composite_food])
        rendered = render_menu(merged)
        filters = render_filter_options(merged)
        self.assertIn(
            f'<li class="menu-item" data-tags="[&quot;egg&quot;, &quot;chicken&quot;]">'
            f'<span class="menu-item-label">{composite_food}',
            rendered,
        )
        self.assertIn('value="egg"', filters)
        self.assertIn('value="chicken"', filters)

    def test_matching_mealviewer_item_without_tags_still_gets_name_based_meat_tag(self):
        merged = backend.merge_week_menus(
            {"Monday 1": ["Chicken Wings", "Cheese Pizza"]},
            {
                "Monday 1": {
                    "foods": ["Chicken Wings"],
                    "snacks": [],
                    "dietary": {},
                    "chef_selections": {},
                }
            },
        )

        self.assertEqual(
            merged["Monday 1"]["dietary"]["Chicken Wings"],
            ["Chicken"],
        )

    def test_fulton_only_pepperoni_pizza_gets_a_pork_filter_tag(self):
        merged = backend.merge_week_menus(
            {
                "Monday 1": [
                    "Pepperoni Pizza",
                    "Chicken Wings",
                    "Cheese Pizza",
                ]
            },
            {},
        )

        self.assertEqual(
            merged["Monday 1"]["dietary"]["Pepperoni Pizza"],
            ["Pork"],
        )
        self.assertEqual(
            merged["Monday 1"]["dietary"]["Chicken Wings"],
            ["Chicken"],
        )
        rendered = render_menu(merged)
        self.assertIn('data-tags="[&quot;pork&quot;]"', rendered)
        self.assertIn('data-tags="[&quot;chicken&quot;]"', rendered)

    def test_bacon_cheeseburger_gets_beef_and_pork_tags(self):
        self.assertEqual(
            backend.get_item_meat_tags(
                {
                    "item_Name": "Bacon Cheeseburger",
                    "item_Type": "Entree",
                    "vegetarian": False,
                }
            ),
            ["Beef", "Pork"],
        )

    def test_website_marked_vegetarian_burger_does_not_get_meat_tags(self):
        self.assertEqual(
            backend.get_item_meat_tags(
                {
                    "item_Name": "Black Bean Burger",
                    "item_Type": "Entree",
                    "vegetarian": True,
                }
            ),
            [],
        )
        self.assertEqual(
            backend.get_item_meat_tags(
                {"item_Name": "Veggie Burger (V)", "item_Type": "Entree"}
            ),
            [],
        )

    def test_vegan_wings_keep_the_vegan_tag_instead_of_a_chicken_tag(self):
        item = {"item_Name": "Vegan Buffalo Wings"}

        self.assertEqual(backend.get_item_dietary_tags(item), ["Vegan"])
        self.assertEqual(backend.get_item_meat_tags(item), [])


class CafeteriaLineTests(unittest.TestCase):
    def test_chef_salad_with_sunflower_seeds_is_in_lettuce_chop_it(self):
        self.assertEqual(
            backend.get_line("Chef Salad w/ Sunflower Seeds"),
            "Lettuce Chop It",
        )

    def test_chicken_nuggets_are_in_go_go_gourmet(self):
        self.assertEqual(
            backend.get_line("Crispy Chicken Nuggets"),
            "Go Go Gourmet",
        )

    def test_tenders_with_belgian_waffle_are_in_hot_spot(self):
        self.assertEqual(
            backend.get_line("Chicken Tenders w/ Belgian Waffle"),
            "Hot Spot",
        )
        self.assertEqual(
            backend.get_line("Chicken Tenders"),
            "Go Go Gourmet",
        )


class SaladBarInfoTests(unittest.TestCase):
    def test_salad_bar_info_popup_explains_customization(self):
        rendered = render_menu(
            {"Thursday 19": {"foods": ["Rice", "Corn"]}}
        )

        self.assertIn(
            'aria-label="Show information about Salad Bar"',
            rendered,
        )
        self.assertIn(
            "Salad bar nutrition and allergen values vary depending on each "
            "student&#x27;s selections and customizations.",
            rendered,
        )


if __name__ == "__main__":
    unittest.main()
