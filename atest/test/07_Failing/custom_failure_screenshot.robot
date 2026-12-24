*** Settings ***
Library      Browser    run_on_failure=Take Screenshot \ custom-fail
Library      OperatingSystem
Resource     imports.resource

Test Tags    slow

*** Test Cases ***
Failing With Custom Screenshot
    New Page    ${ERROR_URL}
    Set Browser Timeout    3s    scope=Test
    TRY
        Click    .nonexisting4
    EXCEPT    TimeoutError: locator.click: Timeout 3000ms exceeded*    type=GLOB    AS    ${error}
        Log    ${error}
    ELSE
        Fail    Click did not fail.
    END

Check Screenshot
    File Should Exist    ${OUTPUT DIR}/browser/screenshot/custom-fail.png
