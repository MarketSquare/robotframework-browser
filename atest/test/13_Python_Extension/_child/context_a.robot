*** Settings ***
Documentation    Context A: Robot Framework imports Browser and MyLibraryA sits alongside it.
...              Started as a child process by ../python_extension.robot, which asserts the exit
...              code and inspects this run's output directory. Three tests are expected to fail.
...              Tests are ordered pairs: `Test Scoped Timeout Is Reverted` and
...              `Previous Page Was Auto Closed` observe what the test before them left behind.

Library          Browser    enable_playwright_debug=${True}
Library          MyLibraryA.py

*** Test Cases ***
Call Browser From Python
    Open Login Page    ${LOGIN_URL}
    ${result} =    Click Heading With Middle Mouse Button
    Should Be Equal    ${result}    evaluated

Outputdir And Validate Work
    Open Login Page    ${LOGIN_URL}
    ${browser_output_dir} =    Get Browser Output Directory
    Should Be Equal    ${browser_output_dir}    ${OUTPUT_DIR}
    ${texts} =    Get Heading With Validate And Then
    Should Be Equal    ${texts}[0]    Login Page
    Should Be Equal    ${texts}[1]    LOGIN PAGE

Set Test Scoped Timeout
    ${previous} =    Set Test Scoped Browser Timeout    3 seconds
    Should Be Equal    ${previous}    10 seconds

Test Scoped Timeout Is Reverted
    ${previous} =    Set Browser Timeout And Return Previous    4 seconds
    Should Be Equal    ${previous}    10 seconds

Open Page Without Closing It
    Open Login Page    ${LOGIN_URL}
    ${pages} =    Get Open Page Count
    Should Be Equal As Integers    ${pages}    1

Previous Page Was Auto Closed
    ${pages} =    Get Open Page Count
    Should Be Equal As Integers    ${pages}    0

Run On Failure Takes Screenshot
    # Expected to fail: Robot Framework calls the keyword, so `run_on_failure` runs.
    Open Login Page    ${LOGIN_URL}
    Click    id=this_element_does_not_exist

Python Call Failure Takes No Screenshot
    # Expected to fail: a call from Python never enters Browser's `run_on_failure`.
    Open Login Page    ${LOGIN_URL}
    Click Missing Element

Decorated Python Call Takes Screenshot
    # Expected to fail: MyLibraryA takes the screenshot itself with a decorator.
    Open Login Page    ${LOGIN_URL}
    Click Missing Element With Screenshot
