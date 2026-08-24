from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "geo_mvp" / "ui" / "index.html"
SCRIPT = ROOT / "geo_mvp" / "ui" / "app.js"
STYLE = ROOT / "geo_mvp" / "ui" / "app.css"
PRODUCT_STYLE = ROOT / "geo_mvp" / "ui" / "product-ui.css"
REFERENCE_STYLE = ROOT / "geo_mvp" / "ui" / "reference-workbench.css"
REFERENCE_LAYOUT_STYLE = ROOT / "geo_mvp" / "ui" / "reference-workbench-layout.css"
REFERENCE_SIDEBAR_STYLE = ROOT / "geo_mvp" / "ui" / "reference-workbench-sidebar.css"


class ProductUiContractTests(unittest.TestCase):
    def setUp(self):
        self.index = INDEX.read_text(encoding="utf-8")
        self.script = SCRIPT.read_text(encoding="utf-8")
        self.style = STYLE.read_text(encoding="utf-8")
        self.product_style = PRODUCT_STYLE.read_text(encoding="utf-8")
        self.reference_style = REFERENCE_STYLE.read_text(encoding="utf-8") if REFERENCE_STYLE.exists() else ""
        self.reference_layout_style = REFERENCE_LAYOUT_STYLE.read_text(encoding="utf-8") if REFERENCE_LAYOUT_STYLE.exists() else ""
        self.reference_sidebar_style = REFERENCE_SIDEBAR_STYLE.read_text(encoding="utf-8") if REFERENCE_SIDEBAR_STYLE.exists() else ""

    def test_global_workbench_is_the_first_primary_navigation_item(self):
        master = self.index.index('class="rail-tab tab active" data-view="master"')
        company = self.index.index('class="rail-tab tab" data-view="company"')
        self.assertLess(master, company)
        self.assertIn('class="side-rail"', self.index)
        self.assertIn('class="side-context"', self.index)

    def test_legacy_folder_tree_navigation_is_removed(self):
        self.assertNotIn('class="side-nav folder-nav"', self.index)
        self.assertNotIn('class="nav-folder', self.index)
        self.assertNotIn('nav-folder-toggle', self.index)

    def test_sidebar_uses_a_consistent_svg_symbol_set(self):
        for icon_id in (
            "icon-brand",
            "icon-dashboard",
            "icon-company",
            "icon-workflow",
            "icon-detection",
            "icon-settings",
        ):
            self.assertIn(f'id="{icon_id}"', self.index)

    def test_global_overview_has_all_required_data_surfaces(self):
        for element_id in (
            "overviewKpis",
            "overviewTrendChart",
            "overviewDeliveryDonut",
            "overviewCompanyTable",
            "overviewPlatformBars",
            "overviewPendingActions",
        ):
            self.assertIn(f'id="{element_id}"', self.index)

    def test_script_renders_the_product_overview_and_context_navigation(self):
        self.assertIn("function renderProductOverview", self.script)
        self.assertIn("function setActiveNavContext", self.script)
        self.assertIn('master: "master"', self.script)
        self.assertIn("renderProductOverview(rows)", self.script)

    def test_product_design_layer_is_present(self):
        for selector in (
            ".side-rail",
            ".side-context",
            ".product-overview",
            ".overview-analysis-surface",
            ".overview-company-table",
        ):
            self.assertIn(selector, self.style)

    def test_final_product_style_is_loaded_after_legacy_css(self):
        legacy = self.index.index('/ui/app.css')
        product = self.index.index('/ui/product-ui.css')
        self.assertLess(legacy, product)
        self.assertIn("--ui-radius-panel: 12px", self.product_style)
        self.assertIn(".side-context .project-state", self.product_style)
        self.assertIn(".overview-company-link:hover", self.product_style)

    def test_reference_workbench_layer_is_loaded_after_product_css(self):
        product = self.index.index('/ui/product-ui.css')
        reference = self.index.index('/ui/reference-workbench.css')
        self.assertLess(product, reference)
        for token in (
            "--reference-canvas",
            "--reference-sidebar",
            "--reference-primary",
            ".reference-overview-shell",
            ".reference-action-queue",
            ".reference-platform-table",
        ):
            self.assertIn(token, self.reference_style)

    def test_reference_overview_has_operational_sections(self):
        for marker in (
            'aria-label="reference-overview"',
            'class="reference-publication-pipeline"',
            'class="reference-action-queue"',
            'class="reference-platform-table"',
            'class="reference-company-summary"',
        ):
            self.assertIn(marker, self.index)

    def test_reference_visual_language_covers_inner_pages(self):
        for token in (
            "--ui-accent: #0052cc",
            ".shell:not(:has(#view-master.active)) .side-rail",
            ".shell:not(:has(#view-master.active)) .context-link.active",
            ".shell:not(:has(#view-master.active)) .global-command-strip",
            ".shell:not(:has(#view-master.active)) .settings-readiness-card",
        ):
            self.assertIn(token, self.reference_style)

    def test_reference_layout_layer_is_loaded_after_visual_layer(self):
        reference = self.index.index('/ui/reference-workbench.css')
        layout = self.index.index('/ui/reference-workbench-layout.css')
        self.assertLess(reference, layout)
        for token in (
            ".company-workspace",
            "#view-content .content-flow-layout",
            "#view-delivery .delivery-planner",
            ".settings-workspace",
        ):
            self.assertIn(token, self.reference_layout_style)

    def test_company_sections_are_a_collapsible_primary_sidebar_folder(self):
        sidebar = self.index.index('id="companySubnav"')
        rail_bottom = self.index.index('class="rail-bottom"')
        self.assertLess(sidebar, rail_bottom)
        for token in (
            ".company-subnav",
            ".side:has(.rail-tab[data-view=\"company\"].active) .company-subnav",
            "contextNav",
        ):
            self.assertIn(token, self.reference_sidebar_style if token != "contextNav" else self.index)

    def test_reference_sidebar_layer_is_loaded_after_layout_layer(self):
        layout = self.index.index('/ui/reference-workbench-layout.css')
        sidebar = self.index.index('/ui/reference-workbench-sidebar.css')
        self.assertLess(layout, sidebar)


if __name__ == "__main__":
    unittest.main()
