*** Settings ***
Resource          imports.resource
Library           ../../library/presenter_mode.py

Suite Setup       Setup Basic Getters
Suite Teardown    Set Retry Assertions For    ${assert_timeout}
Test Setup        Ensure Location    ${LOGIN_URL}

*** Variables ***
${UserNameLabel} =    label[for="username_field"]
${InputUsername} =    id=username_field

*** Test Cases ***
Get Property And Assert
    Get Property    h1    innerText    ==    Login Page
    Get Property    h1    innerText    !=    ${None}
    Get Property    id=progress    innerHTML    contains    <div id="progress_bar" style="width: 10%; heig
    Get Property    id=progress    outerHTML    contains    <div id="progress" style="position:

Get Property With Strict Mode
    [Tags]    slow
    Run Keyword And Expect Error
    ...    *strict mode violation*//input*resolved to ${INPUT_ELEMENT_COUNT_IN_LOGIN} elements*
    ...    Get Property    //input    id
    Set Strict Mode    False    scope=Test
    ${property} =    Get Property    //input    id
    Should Not Be Empty    ${property}

Get Property InnerText
    ${inner_text} =    Get Property    ${UserNameLabel}    innerText
    Should Be Equal    ${inner_text}    User Name:

Get Property Size
    Get Property    ${InputUsername}    type    ==    text

Get Property For Element Property Which Does Not Exist
    Run Keyword And Expect Error
    ...    *Property 'not_here' not found!
    ...    Get Property    ${UserNameLabel}    not_here
    Get Property    ${UserNameLabel}    not_here    ==    ${None}

Get Property And Then .. (Closure)
    ${text} =    Get Property    h1    innerText    then    value.replace('g', 'k')
    Should Be Equal    ${text}    Lokin Pake

Get Attribute
    ${type} =    Get Attribute    id=login_button    type
    Should Be Equal    ${type}    submit

Get Attribute Default Error
    Run Keyword And Expect Error
    ...    *Attribute 'disabled' not found!
    ...    Get Attribute    id=login_button    disabled

Get Attribute And Verify Absense
    Get Attribute    id=login_button    disabled    ==    ${None}

Get Attribute And Return Presents State
    ${present} =    Get Attribute    id=login_button    value    evaluate    value is not None
    Should Be True    ${present}
    ${present} =    Get Attribute    id=login_button    disabled    evaluate    value is None
    Should Be True    ${present}

Get Attribute Names
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    ${attrs} =    Get Attribute Names    [name="readonly_input"]
    FOR    ${attr}    IN    @{attrs}
        ${value} =    Get Attribute    [name="readonly_input"]    ${attr}
        Log    ${attr}=${value}
    END

Get Attribute Names With Strict
    [Tags]    slow
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Run Keyword And Expect Error
    ...    *strict mode violation*//input*resolved to 12 elements*
    ...    Get Attribute Names    //input
    Set Strict Mode    False    scope=Test
    ${attrs} =    Get Attribute Names    //input
    Should Not Be Empty    ${attrs}

Get Attribute Names And Assert Single And Multiple
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Get Attribute Names    [name="readonly_input"]    ==    type    name    value    readonly
    Get Attribute Names    [name="disabled_input"]    contains    disabled
    Get Attribute Names    [name="disabled_input"]    validate    value[-1] == "disabled"
    ${names} =    Get Attribute Names    //title
    Length Should Be    ${names}    0
    ${names} =    Get Attribute Names    [name="select"]
    Length Should Be    ${names}    1

Get Classes
    [Setup]    Ensure Location    ${LOGIN_URL}
    ${classes} =    Get Classes    id=ManyClass
    Should Be Equal    ${classes}    ${{["pure-button", "another", "something", "kala"]}}

Get Classes With Strict
    [Tags]    slow
    [Setup]    Ensure Location    ${LOGIN_URL}
    Run Keyword And Expect Error
    ...    *strict mode violation*//button*resolved to ${BUTTON_ELEMENT_COUNT_IN_LOGIN} elements*
    ...    Get Classes    //button
    Set Strict Mode    False    scope=Test
    ${classes} =    Get Classes    //button
    Should Be Equal    ${classes}    ${{[]}}

Get Classes And Assert
    [Setup]    Ensure Location    ${LOGIN_URL}
    Get Classes    id=ManyClass    contains    another
    Get Classes    id=ManyClass    ==    pure-button    another    something    kala
    Get Classes    id=ManyClass    validate    "tidii" not in value
    Get Classes    id=ManyClass    *=    pure-button    another
    Get Classes    id=ManyClass    ==    pure-button    another    something    kala
    Get Classes    id=ManyClass    validate    "another" in value

Get Element Count
    [Setup]    Ensure Location    ${LOGIN_URL}
    ${count} =    Get Element Count    h1
    Should Be Equal    ${count}    ${1}
    ${count} =    Get Element Count    label
    Should Be Equal    ${count}    ${14}
    ${count} =    Get Element Count    not-existing
    Should Be Equal    ${count}    ${0}

Get Element Count And Assert
    [Setup]    Ensure Location    ${LOGIN_URL}
    Get Element Count    h1    ==    1
    Get Element Count    h1    ==    ${1}
    Get Element Count    label    validate    value == 14
    Get Element Count    label    >    1
    Get Element Count    not-existing    ==
    ${promise} =    Promise To    Get Element Count    label
    ${count} =    Wait For    ${promise}
    Should Be Equal    ${count}    ${14}

Get Style And Assert
    Get Style    h1    ALL    *=    align-content
    Get Style    h1    align-content    ==    normal

Get Style With Element
    ${elem} =    Get Element    h1
    Get Style    ${elem}    align-content    ==    normal

Get Element Size And Assert
    ${expected} =    Evaluate    {'x': 0, 'y': 660, 'width': 40, 'height': 30}
    ${bounding_box} =    Get BoundingBox    \#progress_bar    ALL    ==    ${expected}
    Should Be Equal    ${bounding_box}    ${expected}
    Get BoundingBox    \#progress_bar    ALL    ==    ${{{'x': 0, 'y': 660, 'width': 40, 'height': 30}}}

Get Bounding Box Of Hidden Elements
    VAR    @{hidden_with_bbox} =    id=no-size    id=hidden-visibility-btn
    VAR    @{hidden_without_bbox} =    id=hidden-btn    id=hidden-display-btn
    FOR    ${element}    IN    @{hidden_with_bbox}
        ${bbox} =    Get BoundingBox    ${element}
        Should Be True    ${bbox}
    END
    FOR    ${element}    IN    @{hidden_without_bbox}
        Get BoundingBox    ${element}    x    ==    ${None}    allow_hidden=True
        ${bbox} =    Get BoundingBox    ${element}    ALL    ==    ${None}    allow_hidden=True
        Should Be Equal    ${bbox}    ${None}
        TRY
            Get BoundingBox    ${element}
        EXCEPT    ValueError: Element is not visible and has no bounding box: ${element}
            Log    failed as expected
        ELSE
            Fail    Get BoundingBox did not fail.
        END
    END

Get Element And Assert X
    ${x} =    Get BoundingBox    \#progress_bar    x    ==    0
    Should Be Equal    ${x}    ${0}

Get Element And Assert Y
    Get BoundingBox    \#progress_bar    y    validate    value - 660 == 0

Get Element Width And Height
    ${expected} =    Evaluate    {'w': 40, 'h': 30}
    Get BoundingBox    \#progress_bar    ALL    validate    value['width'] == 40
    ${wh} =    Get BoundingBox    \#progress_bar    ALL    evaluate    {'w': value['width'], 'h': value['height']}
    Should Be Equal    ${wh}    ${expected}

Get Page Source
    Get Page Source    contains    <title>Login Page</title>

Get Page Source Open Shadow DOM
    New Page    ${WEBCOMPONENT_PAGE}
    Get Page Source    not contains    id="inside"
    Get Page Source    not contains    <template shadowrootmode="open">
    Get Page Source    contains    <template shadowrootmode="open">    include_shadow=${True}
    Get Page Source    contains    id="inside"    include_shadow=${True}

Get Page Source Closed Shadow DOM Not Included
    New Page    ${WEBCOMPONENT_PAGE}
    Evaluate JavaScript    ${None}
    ...    () => {
    ...    const host = document.createElement('div');
    ...    host.id = 'closed-shadow-host';
    ...    document.body.appendChild(host);
    ...    const shadow = host.attachShadow({ mode: 'closed' });
    ...    shadow.innerHTML = '<span>Closed Shadow Secret</span>';
    ...    }
    Get Page Source    not contains    Closed Shadow Secret    include_shadow=${True}
    Get Page Source    contains    id="closed-shadow-host"    include_shadow=${True}

Get Page Source Large Content
    Evaluate JavaScript    # robocop: fmt: off=NormalizeSeparators
    ...    ${None}
    ...    () => {
    ...    const marker = document.createElement('div');
    ...    marker.id = 'chunked-page-source-marker';
    ...    marker.textContent = 'chunk-prefix-' + 'A'.repeat(1100000) + '-chunk-suffix';
    ...    document.body.appendChild(marker);
    ...    }
    ${source} =    Get Page Source
    ${source_length} =    Get Length    ${source}
    Should Be True    ${source_length} > 1100000
    Should Contain    ${source}    id="chunked-page-source-marker"
    Should Contain    ${source}    chunk-prefix-
    Should Contain    ${source}    -chunk-suffix

Get Client Size
    ${size} =    Get Client Size
    Should Be True    ${size}[width] > 0
    Should Be True    ${size}[height] > 0

Get Client Size Element
    ${size} =    Get Client Size    \#progress_bar    width    >    0
    Should Be True    ${size}

Get Scroll Position
    [Setup]    Ensure Location    ${TABLES_URL}
    Scroll To    ${None}    100    50
    ${client} =    Get Client Size
    ${position} =    Get Scroll Position
    VAR    &{expected} =    top=${100}    left=${50}
    ...    bottom=${{100 + $client['height']}}    right=${{50 + $client['width']}}
    Dictionaries Should Be Equal    ${position}    ${expected}

Get Scroll Position Element
    [Setup]    Ensure Location    ${TABLES_URL}
    Click    id=divscroll
    Scroll To    id=scrollable    200
    Get Scroll Position    id=scrollable    top    ==    200

Get Scroll Size
    ${size} =    Get Scroll Size
    Scroll Size Should Match Document    ${size}

Get Scroll Size With Strict No Element
    Set Strict Mode    True    scope=Test
    ${size} =    Get Scroll Size
    Scroll Size Should Match Document    ${size}

Get Scroll Size Element
    Evaluate JavaScript    ${None}
    ...    () => {
    ...    const box = document.createElement('div');
    ...    box.id = 'scroll_size_box';
    ...    box.style = 'width: 100px; height: 50px; overflow: auto;';
    ...    box.innerHTML = '<div style="width: 300px; height: 200px;"></div>';
    ...    document.body.append(box);
    ...    }
    VAR    &{expected} =    width=${300}    height=${200}
    Get Scroll Size    id=scroll_size_box    all    ==    ${expected}
    [Teardown]    Evaluate JavaScript    id=scroll_size_box    (box) => box.remove()

Get Viewport Size
    ${size} =    Get Viewport Size
    VAR    &{expected} =    width=${1280}    height=${720}
    Dictionaries Should Be Equal    ${size}    ${expected}

Get Element States
    Wait For Elements State    h1
    ${state} =    Get Element States    h1
    Sort List    ${state}
    VAR    @{expected} =    attached    defocused    enabled    visible
    Lists Should Be Equal    ${state}    ${expected}

Get Element States Check Hidden And Retry
    [Tags]    slow
    Set Retry Assertions For    2 sec    scope=Test
    Click    id=goes_hidden
    Get Element States    id=goes_hidden    *=    hidden

Get Element States Checkboxes And RadioButton Checked
    [Setup]    Ensure Location    ${FORM_URL}
    Wait For Elements State    [name='can_send_sms']
    Get Element States    [name='can_send_sms']    *=    unchecked
    Get Element States    [name='can_send_email']    *=    checked
    Get Element States    [name='can_send_email']    not contains    unchecked
    Get Element States    [name='can_send_sms']    not contains    checked
    Get Element States    [name="sex"][value="female"]    contains    checked
    Get Element States    [name="sex"][value="male"]    not contains    checked

Get Element States Focused
    [Setup]    Ensure Location    ${FORM_URL}
    Wait For Elements State    textarea[name="comment"]
    Focus    textarea[name="comment"]
    Get Element States    textarea[name="comment"]    contains    focused
    Get Element States    textarea[name="comment"]    not contains    defocused
    Get Element States    [name='can_send_sms']    contains    defocused
    Get Element States    [name='can_send_sms']    not contains    focused
    Focus    [name='can_send_sms']
    Get Element States    textarea[name="comment"]    contains    defocused
    Get Element States    textarea[name="comment"]    not contains    focused
    Get Element States    [name='can_send_sms']    contains    focused
    Get Element States    [name='can_send_sms']    not contains    defocused

Get Element States Readonly Disabled
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Wait For Elements State    [name="enabled_input"]
    Get Element States    [name="enabled_input"]
    Get Element States    [name="enabled_input"]    contains    enabled    editable
    Get Element States    [name="readonly_input"]    contains    enabled    readonly
    Get Element States    [name="disabled_input"]    contains    disabled    readonly
    Get Element States    [name="enabled_input_button"]    contains    enabled    editable
    Get Element States    [name="disabled_input_button"]    contains    disabled    readonly
    Get Element States    [name="select"]    contains    enabled    editable
    Get Element States    id=enabled_option    contains    selected
    Get Element States    id=disabled_option    contains    deselected
    Get Element States    [name='disabled_button']    contains    disabled    readonly
    Get Element States    [name='disabled_only']    contains    disabled    readonly

Get Element States Then Flag Operations
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Wait For Elements State    [name="enabled_input"]
    ${filtered} =    Get Element States    [name="enabled_input"]    evaluate    value & (visible | attached)
    VAR    @{exp} =    attached    visible
    Lists Should Be Equal    ${filtered}    ${exp}

Get Element States Validate Flag Operations
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Wait For Elements State    [name="enabled_input"]
    Get Element States    [name="enabled_input"]    validate    value | (visible | attached)

Get Element States Return Single Element
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Wait For Elements State    [name="enabled_input"]
    ${visibility} =    Get Element States    [name="enabled_input"]    then    value & visible
    Should Be Equal    visible    @{visibility}
    ${hiddibility} =    Get Element States    [name="enabled_input"]    then    value & hidden
    Should Be Equal    ${{[]}}    ${hiddibility}

Get Element States Return Flags
    [Setup]    Ensure Location    ${ELEMENT_STATE_URL}
    Wait For Elements State    [name="enabled_input"]
    ${flags} =    Get Element States    [name="enabled_input"]    return_names=False
    Should Be True    $flags & (type($flags).attached | type($flags).visible) == 5
    Wait For Elements State    [name="enabled_input"]    stable
    ${input_state} =    Get Element States    [name="enabled_input"]    return_names=False
    Wait For Elements State    [name="enabled_password"]    stable
    ${pwd_state} =    Get Element States    [name="enabled_password"]    return_names=False
    Should Be Equal    ${input_state}    ${pwd_state}

Get Console Log Test
    [Setup]    Setup Basic Getters
    ${first} =    Get Console Log    then    len(value)
    Click With Options    "Click with Options"    left    ALT    SHIFT
    # Sometimes test app emist React Router Future Flag Warning: React Router ...
    # And sometimes it does not. This is to handle that problem.
    ${logs} =    Get Console Log    validate    len(value) == 5 or len(value) == 3
    ${logs_len} =    Get Length    ${logs}
    IF    $logs_len == 5
        VAR    ${index1} =    ${2}
        VAR    ${index2} =    ${3}
        VAR    ${index3} =    ${4}
    ELSE
        VAR    ${index1} =    ${0}
        VAR    ${index2} =    ${1}
        VAR    ${index3} =    ${2}
    END
    Should Be Equal    ${logs}[${index1}][type]    log
    Should Start With    ${logs}[${index1}][text]    Mouse button: left
    Should Be True    $logs[${index1}]['location']['url'].startswith('${LOGIN_URL[:-2]}')
    Should Be Equal    ${logs}[${index2}][type]    error
    Should Be Equal    ${logs}[${index2}][text]    1
    Should Be Equal    ${logs}[${index3}][type]    warning
    ${delay} =    Get Text    id=mouse_delay_time
    Should Be Equal    ${logs}[${index3}][text]    ${delay}
    ${errors} =    Get Page Errors    validate    len(value) == 1
    Should Be Equal    ${errors}[0][name]    EvalError
    Should Be Equal    ${errors}[0][message]    You are not allowed to use this site
    VAR    ${last_time} =    ${errors}[-1][time]
    Should Be True
    ...    datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.strptime($last_time, '%Y-%m-%dT%H:%M:%S.%f%z') < datetime.timedelta(seconds=1)
    Get Console Log    validate    len(value) == 0
    Get Page Errors    validate    len(value) == 0
    Sleep    500ms
    Click With Options    "Click with Options"    left    ALT    SHIFT
    ${last} =    Get Console Log    validate    len(value) == 3
    Get Console Log    validate    len(value) == $first + len($logs) + len($last)    full=True
    Get Page Errors    validate    len(value) == 1
    ${now} =    Evaluate    datetime.datetime.now(datetime.timezone.utc)
    ${first_log} =    Get Console Log    then    value[0]    full=True    last=500ms
    Should Be True
    ...    $now - datetime.datetime.strptime($first_log['time'], '%Y-%m-%dT%H:%M:%S.%f%z') < datetime.timedelta(seconds=0.5)

*** Keywords ***
Scroll Size Should Match Document
    [Arguments]    ${size}
    ${width} =    Evaluate JavaScript    ${None}    () => document.scrollingElement.scrollWidth
    ${height} =    Evaluate JavaScript    ${None}    () => document.scrollingElement.scrollHeight
    VAR    &{expected} =    width=${width}    height=${height}
    Dictionaries Should Be Equal    ${size}    ${expected}

Setup Basic Getters
    Close Page    ALL
    Ensure Open Page    ${LOGIN_URL}
    ${assert_timeout} =    Set Retry Assertions For    2 sec
    VAR    ${assert_timeout} =    ${assert_timeout}    scope=SUITE
