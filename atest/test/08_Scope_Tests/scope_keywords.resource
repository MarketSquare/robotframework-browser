*** Settings ***
Resource    ../keywords.resource
Library     scope_logger.py

*** Variables ***
${SERVER_URL} =         http://${SERVER}/
${FRAME_URL} =          framing.html?url=
${IFRAME_PREFIX} =      id=iframe_id >>>
${WAIT_URL_FRAMED} =    ${SERVER_URL}${FRAME_URL}waitfor.html
${WAIT_URL_DIRECT} =    ${SERVER_URL}waitfor.html
${LOAD_TIMEOUT} =       10 s

*** Keywords ***
Timeout Should Be
    [Arguments]    ${expected_ms}
    Run Keyword And Expect Error
    ...    *Timeout ${expected_ms}ms exceeded*
    ...    Click    id=not_here

Assertion Retry Should Be
    [Arguments]    ${expected_ms}
    ${start_time} =    Get Current Date
    Run Keyword And Expect Error    *    Get Element States    id=not_here    contains    readonly
    Assert Retried For At Least    ${start_time}    ${expected_ms}

Strict Mode Should Be
    [Arguments]    ${status}
    Wait For Elements State    input >> nth=0    attached    ${LOAD_TIMEOUT}
    IF    ${status}
        Run Keyword And Expect Error    *strict mode violation*    Get Text    input
    ELSE
        Get Text    input
    END

Wait For Framed Page
    Wait For Elements State
    ...    !prefix ${IFRAME_PREFIX} id=setdelay
    ...    attached
    ...    ${LOAD_TIMEOUT}

Open Framed Page
    Go To    ${WAIT_URL_FRAMED}    timeout=${LOAD_TIMEOUT}
    Wait For Framed Page

Ensure Browser Page
    New Browser    ${BROWSER}    headless=${HEADLESS}
    ${page_ids} =    Get Page Ids
    IF    len($page_ids) == 0
        New Page
    ELSE
        Switch To Page    ${page_ids}[0]
    END

Ensure Open Framed Page
    Ensure Browser Page
    Open Framed Page

Open Framed Page In New Page
    New Page
    Open Framed Page

Open Direct Page
    Go To    ${WAIT_URL_DIRECT}    timeout=${LOAD_TIMEOUT}

Ensure Open Direct Page
    Ensure Browser Page
    Open Direct Page
