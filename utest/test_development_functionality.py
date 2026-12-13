from Browser.keywords.playwright_state import PlaywrightState


def test_pause_on_failure():
    def whole_lib():
        pass

    whole_lib.pause_on_failure = set()
    whole_lib.playwright = whole_lib
    browser = PlaywrightState(whole_lib)

    def fake_new_browser(*args, **kwargs):
        return "browser=123"

    def func(*args, **kwargs):
        pass

    browser.new_browser = fake_new_browser
    browser.new_context = func
    browser.new_page = func
    browser.open_browser()
    assert whole_lib.pause_on_failure == {"browser=123"}

    whole_lib.pause_on_failure.clear()
    browser.open_browser(pause_on_failure=False)
    assert whole_lib.pause_on_failure == set()
