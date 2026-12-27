*** Settings ***
# robocop: off=no-documentation
Documentation     Child process of ../python_extension.robot, which expects one test to fail.
...               Counterpart of context_b.robot without the listener; keep the two in step.

Library           MyLibraryB_no_listener.py

Suite Teardown    Close Browser Library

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

Test Scoped Timeout Leaks To Next Test
    ${previous} =    Set Browser Timeout And Return Previous    4 seconds
    Should Be Equal    ${previous}    3 seconds

Open Page Without Closing It
    Open Login Page    ${LOGIN_URL}
    ${pages} =    Get Open Page Count
    Should Be Equal As Integers    ${pages}    3

Previous Page Is Still Open
    ${pages} =    Get Open Page Count
    Should Be Equal As Integers    ${pages}    3

Run On Failure Does Not Take Screenshot
    Open Login Page    ${LOGIN_URL}
    Click Missing Element
