import io
import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import backend
from app import render_menu, render_page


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


class CafeteriaLineTests(unittest.TestCase):
    def test_chef_salad_with_sunflower_seeds_is_in_lettuce_chop_it(self):
        self.assertEqual(
            backend.get_line("Chef Salad w/ Sunflower Seeds"),
            "Lettuce Chop It",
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
