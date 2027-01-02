*** Settings ***
Library           Browser    run_on_failure=None    enable_playwright_debug=${True}    navigation_timeout=250ms
Resource          imports.resource

Suite Setup       Open Browser With Default Navigation Timeout
Suite Teardown    Close Browser

Test Tags         timeout    no-iframe

*** Variables ***
${err_goto} =     page.goto: Timeout 1ms exceeded.
${err_click} =    SEPARATOR=
...               locator.click: Timeout 100ms exceeded.

*** Test Cases ***
Test GoTo With Short Default Timeout
    New Page
    Set Browser Timeout    1ms
    Run Keyword And Expect Error    *${err_goto}*    Go To    ${LOGIN_URL}
    Wait For Elements State    //h1    visible    timeout=2 s

Test Overriding With Long
    New Context
    Set Browser Timeout    10 s
    New Page    ${FORM_URL}
    Go To    about:blank

Test Overriding With Short
    New Context
    Set Browser Timeout    10 s
    New Page    ${FORM_URL}
    Set Browser Timeout    1 ms
    Run Keyword And Expect Error    *${err_goto}*    Go To    ${LOGIN_URL}
    Wait For Elements State    //h1    visible    timeout=2 s

Test Assertion Timeouts
    New Context
    Set Browser Timeout    10 s
    New Page    ${LOGIN_URL}
    ${old} =    Set Retry Assertions For    0s
    Run Keyword And Expect Error    *    Get Title    ==    Wrong title
    Get Title    ==    Login Page
    Set Retry Assertions For    ${old}

Set Browser Timeout Should Return Old Value
    New Context
    ${old} =    Set Browser Timeout    1 min
    ${new} =    Set Browser Timeout    ${old}
    Should Be Equal    ${new}    1 minute

Set Browser Timeout Should Fail With Invalid Value And Not Change Existing Value
    New Context
    Run Keyword And Expect Error
    ...    ValueError: Argument 'timeout' got value 'NaN' that cannot be converted to timedelta*
    ...    Set Browser Timeout    NaN
    ${old} =    Set Browser Timeout    1 min
    ${new} =    Set Browser Timeout    ${old}
    Should Not Be Equal    ${old}    Nan
    Should Be Equal    ${new}    1 minute

Calling Set Browser Timeout Without Open Context Should Not Fail
    Set Browser Timeout    1s
    Close Browser    ALL
    Set Browser Timeout    1s

Check Timeout Tips
    New Page    ${LOGIN_URL}
    Set Browser Timeout    0.1s
    Run Keyword And Expect Error    *${err_click}*    Click    nothing

Navigation Timeout Precedence
    New Page
    Set Browser Timeout    120ms    Test
    ${previous} =    Set Navigation Timeout    75ms    Test
    Should Be Equal    ${previous}    ${None}
    Navigation Should Time Out    75
    Navigation Should Time Out    35    35ms
    ${configured} =    Set Navigation Timeout    ${previous}    Test
    Should Be Equal    ${configured}    75 milliseconds
    Navigation Should Time Out    120
    Set Browser Timeout    150ms    Test
    Navigation Should Time Out    150
    Set Navigation Timeout    0    Test
    Go To    ${ROOT_URL}api/respond/navigation?delay=300
    ${zero} =    Set Navigation Timeout    65ms    Test
    Should Be Equal    ${zero}    0 seconds

Test Scoped Navigation Timeout Expires
    ${previous} =    Set Navigation Timeout    70ms    Test
    Should Be Equal    ${previous}    ${None}

Implicit Context Uses Browser Timeout For Click
    Close Context    ALL
    Set Browser Timeout    140ms    Test
    Set Navigation Timeout    55ms    Test
    New Page    about:blank
    Run Keyword And Expect Error    *locator.click: Timeout 140ms exceeded*    Click    id=missing

*** Keywords ***
Open Browser With Default Navigation Timeout
    New Browser    headless=${HEADLESS}
    New Page
    Navigation Should Time Out    250
    ${imported} =    Set Navigation Timeout    ${None}
    Should Be Equal    ${imported}    250 milliseconds
    Close Context

Navigation Should Time Out
    [Arguments]    ${milliseconds}    ${timeout}=${None}
    Run Keyword And Expect Error
    ...    *Timeout ${milliseconds}ms exceeded*
    ...    Wait For Navigation    **/never-visited    timeout=${timeout}
