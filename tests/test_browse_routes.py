"""Integration tests for public browsing routes in app.py."""

import pytest


class TestHomeRoute:
    def test_home_renders_totals_and_upcoming_deadlines(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "StudyFinder" in html
        # Total opportunities is 8 in our test fixture; upcoming closing excludes past & NULL (6 open with future dates, limited to 5)
        assert "MIT Presidential Fellowship" in html
        assert "Commonwealth Shared Award" not in html
        # describe() strips SAMPLE DATA / PLACEHOLDER suffixes from displayed card text
        assert "SAMPLE DATA" not in html
        assert "PLACEHOLDER" not in html


class TestSearchRoute:
    def test_search_pagination_defaults_and_second_page(self, client):
        page1 = client.get("/search")
        assert page1.status_code == 200
        html1 = page1.get_data(as_text=True)
        assert "8 opportunities" in html1
        assert html1.count('class="opp-card') == 6

        page2 = client.get("/search?page=2")
        assert page2.status_code == 200
        html2 = page2.get_data(as_text=True)
        assert html2.count('class="opp-card') == 2

    @pytest.mark.parametrize("raw_page", ["0", "-5", "notanint"])
    def test_search_invalid_or_nonpositive_page_falls_back_to_first_page(self, client, raw_page):
        resp = client.get(f"/search?page={raw_page}")
        assert resp.status_code == 200
        assert resp.get_data(as_text=True).count('class="opp-card') == 6

    def test_search_out_of_range_page_clamps_to_last_page(self, client):
        resp = client.get("/search?page=99")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert html.count('class="opp-card') == 2
        assert "Showing 7–8 of 8 opportunities" in html

    @pytest.mark.parametrize(
        ("query", "expected_title"),
        [
            ("mit", "MIT Presidential Fellowship"),
            ("MIT", "MIT Presidential Fellowship"),
            ("eth", "MSc Data Science"),
            ("tum", "MSc Computer Science"),
            ("oxford", "PhD Research in Machine Learning"),
            ("tud", "Solar Energy Doctoral Fellowship"),
            ("uoft", "MEng Electrical Engineering"),
            ("  Solar  ", "Solar Energy Doctoral Fellowship"),
        ],
    )
    def test_search_keyword_and_alias_expansion(self, client, query, expected_title):
        resp = client.get("/search", query_string={"q": query})
        assert resp.status_code == 200
        assert expected_title in resp.get_data(as_text=True)

    def test_search_filters_by_type_country_subject_and_funding(self, client):
        resp = client.get(
            "/search",
            query_string={
                "type": "scholarship",
                "country": "Germany",
                "subject": "Engineering",
                "funding": "Full",
            },
        )
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "1 opportunity" in html
        assert "DAAD Development Scholarship" in html

    def test_search_degree_filter_includes_any_degree_level(self, client):
        resp = client.get("/search", query_string={"degree": "PhD"})
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        # 2 PhD rows + 1 'Any' row = 3 opportunities
        assert "3 opportunities" in html
        assert "Commonwealth Shared Award" in html
        assert "PhD Research in Machine Learning" in html

    def test_search_open_only_excludes_expired_deadlines_but_keeps_null(self, client):
        resp = client.get("/search", query_string={"open_only": "1", "page": "1"})
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "7 opportunities" in html
        assert "Commonwealth Shared Award" not in html

        page2 = client.get("/search", query_string={"open_only": "1", "page": "2"})
        assert "PhD Research in Machine Learning" in page2.get_data(as_text=True)

    @pytest.mark.parametrize(
        ("sort_key", "first_expected"),
        [
            ("title", "Commonwealth Shared Award"),
            ("newest", "Solar Energy Doctoral Fellowship"),
            ("deadline", "Commonwealth Shared Award"),
            ("unknown_sort", "Commonwealth Shared Award"),
        ],
    )
    def test_search_sort_options(self, client, sort_key, first_expected):
        resp = client.get("/search", query_string={"sort": sort_key})
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        first_card_pos = html.find('class="opp-card')
        assert first_card_pos != -1
        assert first_expected in html[first_card_pos : first_card_pos + 1500]

    def test_search_no_matching_results_renders_empty_state(self, client):
        resp = client.get("/search", query_string={"q": "nonexistent-xyz-999"})
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "0 opportunities" in html
        assert "Nothing matches those filters" in html


class TestMapAndDetailRoutes:
    def test_map_route_renders(self, client):
        resp = client.get("/map")
        assert resp.status_code == 200
        assert "Destination map" in resp.get_data(as_text=True)

    def test_detail_route_valid_opportunity(self, client):
        resp = client.get("/opportunity/1")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "MIT Presidential Fellowship" in html
        assert "Massachusetts Institute of Technology" in html
        assert "SAMPLE DATA" not in html
        assert "Sample entry" in html

    def test_detail_route_missing_opportunity_returns_404(self, client):
        resp = client.get("/opportunity/99999")
        assert resp.status_code == 404

    def test_detail_route_non_integer_id_returns_404(self, client):
        resp = client.get("/opportunity/not-an-id")
        assert resp.status_code == 404
