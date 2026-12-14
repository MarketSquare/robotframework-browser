*** Settings ***
Resource          imports.resource

Suite Setup       New Context
Suite Teardown    Close Context

*** Test Cases ***
Reload
    New Page    ${WELCOME_URL}
    Evaluate JavaScript    h1    (heading) => heading.textContent = 'Before default reload'
    Get Text    h1    ==    Before default reload
    Reload
    Get Text    h1    ==    Welcome Page
    Evaluate JavaScript    h1    (heading) => heading.textContent = 'Before configured reload'
    Get Text    h1    ==    Before configured reload
    Reload    timeout=10s    waitUntil=load
    Get Text    h1    ==    Welcome Page

Reload Uses Custom Timeout And Wait Until
    New Page    ${STALLED_PAGE}    wait_until=commit
    Reload    waitUntil=commit
    Run Keyword And Expect Error    *Timeout 100ms exceeded*    Reload    timeout=100ms
