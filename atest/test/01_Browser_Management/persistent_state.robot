*** Settings ***
Resource          imports.resource
Library           ../../library/node_working_directory.py

Suite Teardown    Close Browser    ALL

*** Test Cases ***
New Persistent Context Creates A Browser And A Context
    [Tags]    install-smoke
    New Persistent Context

    ${browser_id} =    Switch Browser    CURRENT
    Should Not Be Equal    ${browser_id}    NO CONTEXT OPEN
    ${context_id} =    Switch Context    CURRENT
    Should Not Be Equal    ${context_id}    NO CONTEXT OPEN
    Close Context

Relative userDataDir Is Not Relative To The Working Directory
    [Tags]    no-docker-pr
    # Today Playwright resolves it against the working directory of the Node process; issue #5620 changes this.
    New Persistent Context    userDataDir=pinned-relative-profile    url=${LOGIN_URL}
    Directory Should Not Exist    ${EXECDIR}${/}pinned-relative-profile
    [Teardown]    Run Keywords
    ...    Close Browser
    ...    AND
    ...    Remove From Node Working Directory    pinned-relative-profile

Switching Between Two Persistent Contexts Works
    Get Browser Catalog
    ${browser_1}    ${context_1}    ${page_1} =    New Persistent Context    url=${LOGIN_URL}
    Get Browser Catalog
    ${url_1} =    Get Url
    ${title_1} =    Get Title

    ${browser_2}    ${context_2}    ${page_2} =    New Persistent Context    url=${FORM_URL}
    Get Browser Catalog
    ${url_2} =    Get Url
    ${title_2} =    Get Title

    Should Be Equal    ${browser_1}    ${browser_2}

    Switch Context    ${context_1}
    Get URL    ==    ${url_1}
    Get Title    ==    ${title_1}
    Get Page Ids    ACTIVE    ACTIVE    ACTIVE    equals    ${page_1}[page_id]
    ${switch_id} =    Switch Context    CURRENT
    Should Be Equal    ${context_1}    ${switch_id}

    Switch Context    ${context_2}
    Get URL    ==    ${url_2}
    Get Title    ==    ${title_2}
    Get Page Ids    ACTIVE    ACTIVE    ACTIVE    equals    ${page_2}[page_id]
    ${switch_id} =    Switch Context    CURRENT
    Should Be Equal    ${context_2}    ${switch_id}

    Close Context
    Close Context

New Context Fails With Persistent Context
    New Persistent Context
    Run Keyword And Expect Error
    ...    Error: Cannot create a new context in chromium, because its context is persistent or adopted. Open a new browser first.
    ...    New Context

New Persistent Context Can Use An URL
    Close Browser    ALL
    New Persistent Context    url=${WELCOME_URL}
    Get Url    ==    ${WELCOME_URL}

New Persistent Context Creates An Empty Page
    Close Browser    ALL
    New Persistent Context
    Get Browser Catalog
    Get Title    ==    ${EMPTY}
    Get Url    ==    about:blank

New Persistent Context Open New Pages
    Set Retry Assertions For    5s    scope=Test
    Close Browser    ALL
    New Persistent Context    url=${WELCOME_URL}
    Click    "Open html"
    Get Browser Catalog    validate    len(value[0]['contexts'][0]['pages']) == 2
    Get Url    ==    ${WELCOME_URL}
    Switch Page    NEW
    Get Url    ==    ${ERROR_URL}

New Persistent Context Cleaned Up After Timeout
    [Tags]    slow
    [Setup]    Close Browser    ALL
    Set Browser Timeout    1s    Test
    ${catalog_1} =    Get Browser Catalog
    TRY
        New Persistent Context    url=${SLOW_PAGE}    timeout=1s
    EXCEPT    *Timeout*    type=GLOB
        ${catalog_2} =    Get Browser Catalog
        Should Be Equal    ${catalog_1}    ${catalog_2}
    ELSE
        Fail    New Persistent Context did not fail.
    END
    New Browser
    New Page    url=${ERROR_URL}
    Get Title    ==    Error Page
    New Persistent Context    url=${WELCOME_URL}
    Get Title    ==    Welcome Page
    ${catalog_3} =    Get Browser Catalog
    TRY
        New Persistent Context    url=${SLOW_PAGE}    timeout=1s
    EXCEPT    *Timeout*    type=GLOB
        ${catalog_4} =    Get Browser Catalog
        Should Be Equal    ${catalog_3}    ${catalog_4}
    ELSE
        Fail    New Persistent Context did not fail.
    END
    Get Title    ==    Welcome Page
