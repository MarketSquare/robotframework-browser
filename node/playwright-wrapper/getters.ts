// Copyright 2020-     Robot Framework Foundation
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

import { ElementHandle, Locator, Page } from 'playwright';
import { errors } from 'playwright';

import { logger } from './browser_logger';
import { MAX_RESPONSE_CHUNK_BYTES, splitUtf8ByMaxBytes } from './chunking';
import * as pb from './generated/playwright';
import { exists, findLocator } from './playwright-invoke';
import { PlaywrightState } from './playwright-state';
import { boolResponse, intResponse, jsonResponse, listStringResponse, stringResponse } from './response-util';

type AriaSnapshotOptions = NonNullable<Parameters<Locator['ariaSnapshot']>[0]>;

function ariaSnapshotOptions(request: pb.Request_AriaSnapShot): AriaSnapshotOptions {
    const options: AriaSnapshotOptions = {};
    if (request.mode) {
        options.mode = request.mode as AriaSnapshotOptions['mode'];
    }
    if (request.depth > 0) {
        options.depth = request.depth;
    }
    if (request.boxes) {
        options.boxes = true;
    }
    return options;
}

export async function getAriaSnapshot(
    request: pb.Request_AriaSnapShot,
    state: PlaywrightState,
): Promise<pb.Response_String> {
    const selector = request.locator;
    const strictMode = request.strict;
    const options = ariaSnapshotOptions(request);
    const locator = await findLocator(state, selector, strictMode, true);
    const snapshot = await locator.ariaSnapshot(options);
    logger.info(`Aria snapshot for ${selector} with options ${JSON.stringify(options)}: ${snapshot}`);
    return stringResponse(snapshot, 'Aria snapshot received successfully.');
}

export async function getTitle(page: Page): Promise<pb.Response_String> {
    const title = await page.title();
    return stringResponse(title, 'Active page title is: ' + title);
}

export async function getUrl(page: Page): Promise<pb.Response_String> {
    const url = page.url();
    return stringResponse(url, url);
}

export async function getElementCount(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Int> {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, false);
    let count = 0;
    try {
        count = await locator.count();
    } catch (e) {
        if (!(e instanceof Error && e.message.includes('failed to find frame for selector'))) {
            throw e;
        }
    }
    return intResponse(count, `Found ${count} element(s).`);
}

export async function getSelections(locator: Locator): Promise<pb.Response_Select> {
    const selectElement = await locator.elementHandle();
    const selectOptions = await selectElement?.evaluate((e) => {
        return Array.from((e as HTMLSelectElement).options).map((option) => ({
            label: option.label,
            value: option.value,
            index: option.index,
            selected: option.selected,
        }));
    });
    const entry: pb.Types_SelectEntry[] = [];
    if (selectOptions) {
        const entries = selectOptions.map((e) => ({
            value: e.value,
            label: e.label,
            index: e.index,
            selected: e.selected,
        }));
        logger.info(`Option entries: ${entries.length}`);
        logger.info(`Selected entries: ${entries.filter((e) => e.selected).length}`);
        entry.push(...entries);
    }
    return { entry };
}

export async function getSelectContent(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Select> {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, true);
    await locator.elementHandle();
    return await getSelections(locator);
}

export async function getDomProperty(
    request: pb.Request_ElementProperty,
    state: PlaywrightState,
): Promise<pb.Response_String> {
    const content = await getProperty(request, state);
    return stringResponse(JSON.stringify(content), 'Property received successfully.');
}

enum TextType {
    allInnerTexts = 'allInnerTexts',
    allTextContents = 'allTextContents',
    innerText = 'innerText',
    inputValue = 'inputValue',
    innerHTML = 'innerHTML',
    ROBOT_FRAMEWORK_BROWSER_NO_SET = 'ROBOT_FRAMEWORK_BROWSER_NO_SET',
}

async function getInnerText(locator: Locator): Promise<string> {
    const innerText = await locator.innerText();
    if (innerText !== '') {
        return innerText;
    }
    // Firefox does not render the options of a drop-down <select>, so its innerText is empty there.
    return await locator.evaluate((e) =>
        e.tagName === 'SELECT'
            ? Array.from((e as HTMLSelectElement).options, (option) => option.text)
                  .filter((text) => text !== '')
                  .join('\n')
            : '',
    );
}

async function _getTextContentNoTextType(locator: Locator): Promise<string[]> {
    logger.info(`Getting text content without text type`);
    const tag = await locator.evaluate((e) => e.tagName);
    if (tag === 'TEXTAREA' || tag === 'INPUT') {
        logger.info(`Element is ${tag}, get inputValue`);
        const inputValue = await locator.inputValue();
        return [inputValue];
    } else {
        logger.info(`Locator was not an <input> or <textarea> element, falling back to innerText.`);
        return [await getInnerText(locator)];
    }
}

async function getTextContent(locator: Locator, textType: TextType): Promise<string[]> {
    logger.info(`Getting text content with text type ${textType}`);
    switch (textType) {
        case TextType.ROBOT_FRAMEWORK_BROWSER_NO_SET:
            return await _getTextContentNoTextType(locator);
        case TextType.allInnerTexts:
            logger.info(`Getting allInnerTexts`);
            return await locator.allInnerTexts();
        case TextType.allTextContents:
            logger.info(`Getting allTextContents`);
            return await locator.allTextContents();
        case TextType.innerHTML:
            logger.info(`Getting innerHTML`);
            return [await locator.innerHTML()];
        case TextType.inputValue:
            logger.info(`Getting inputValue`);
            return [await locator.inputValue()];
        case TextType.innerText:
            logger.info(`Getting innerText`);
            return [await getInnerText(locator)];
    }
}

export async function getText(
    request: pb.Request_ElementSelectorWithTextType,
    state: PlaywrightState,
): Promise<pb.Response_ListString> {
    const selector = request.selector;
    const strict = request.strict;
    const textType = request.textType;
    const locator = await findLocator(state, selector, strict, true);
    let content: string[];
    const textTypeEnum = TextType[textType as keyof typeof TextType];
    try {
        content = await getTextContent(locator, textTypeEnum);
        logger.info(
            `Retrieved text for element ${selector} containing '${JSON.stringify(content)}' with text type ${textType}`,
        );
    } catch (e) {
        if (e instanceof Error) {
            logger.error(e);
        }
        throw e;
    }
    let textTypeString: string;
    if (textTypeEnum !== TextType.ROBOT_FRAMEWORK_BROWSER_NO_SET) {
        textTypeString = ` with text type ${textType}.`;
    } else {
        textTypeString = '.';
    }
    return listStringResponse(content, `Text received successfully${textTypeString}`);
}

export async function getBoolProperty(
    request: pb.Request_ElementProperty,
    state: PlaywrightState,
): Promise<pb.Response_Bool> {
    const selector = request.selector;
    const content = await getProperty(request, state);
    return boolResponse(content || false, 'Retrieved dom property for element ' + selector + ' containing ' + content);
}

async function getProperty(request: pb.Request_ElementProperty, state: PlaywrightState) {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = findLocator(state, selector, strictMode, true);
    try {
        const element = await (await locator).elementHandle();
        const propertyName = request.property;
        const property = await element?.getProperty(propertyName);
        const content = await property?.jsonValue();
        logger.info(`Retrieved dom property for element ${selector} containing ${content}`);
        return content;
    } catch (e) {
        if (e instanceof Error) {
            logger.error(e);
        }
        throw e;
    }
}

export async function getElementAttribute(
    request: pb.Request_ElementProperty,
    state: PlaywrightState,
): Promise<pb.Response_String> {
    const content = await getAttributeValue(request, state);
    return stringResponse(JSON.stringify(content), 'Property received successfully.');
}

async function getAttributeValue(request: pb.Request_ElementProperty, state: PlaywrightState) {
    const selector = request.selector;
    const strictMode = request.strict;
    const attributeName = request.property;
    const locator = await findLocator(state, selector, strictMode, true);
    await locator.elementHandle();
    const attribute = await locator.getAttribute(attributeName);
    logger.info(`Retrieved attribute for element ${selector} containing ${attribute}`);
    return attribute;
}

const stateEnum = {
    attached: 1,
    detached: 2,
    visible: 4,
    hidden: 8,
    enabled: 16,
    disabled: 32,
    editable: 64,
    readonly: 128,
    selected: 256,
    deselected: 512,
    focused: 1024,
    defocused: 2048,
    checked: 4096,
    unchecked: 8192,
    stable: 16384,
};

async function getCheckedState(locator: Locator) {
    try {
        return (await locator.isChecked()) ? stateEnum.checked : stateEnum.unchecked;
    } catch {
        return 0;
    }
}

async function getSelectState(element: ElementHandle) {
    if (await element.evaluate((e) => 'selected' in e)) {
        return (await element.evaluate((e) => (e as HTMLOptionElement).selected))
            ? stateEnum.selected
            : stateEnum.deselected;
    } else {
        return 0;
    }
}

export async function getElementStates(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Json> {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, true);
    let states: number;
    try {
        await locator.waitFor({ state: 'attached', timeout: 250 });
        states = stateEnum.attached;
        states += (await locator.isVisible()) ? stateEnum.visible : stateEnum.hidden;
        states += (await locator.isEnabled()) ? stateEnum.enabled : stateEnum.disabled;
        const disabled = await locator.getAttribute('disabled');
        try {
            const editable = await locator.isEditable();
            if (editable && disabled === null) {
                logger.info(`Element ${selector} is editable: ${editable}`);
                states += stateEnum.editable;
            } else if (!editable && disabled !== null) {
                logger.info(`Element ${selector} is disabled: ${disabled}`);
                states += stateEnum.readonly;
            } else {
                logger.info(`Element ${selector} is readonly: ${!editable}`);
                states += stateEnum.readonly;
            }
        } catch (error) {
            logger.info(`Element ${selector} is not editable: ${String(error)}`);
            if (disabled !== null) {
                logger.info(`Element ${selector} is disabled: ${disabled} and therefore readonly`);
                states += stateEnum.readonly;
            }
        }
        logger.info('Checking checked state');
        states += await getCheckedState(locator);
        try {
            const element = await locator.elementHandle();
            exists(element, 'Locator did not resolve to elementHandle.');
            states += await getSelectState(element);
            states += (await element.evaluate((e) => document.activeElement === e))
                ? stateEnum.focused
                : stateEnum.defocused;
        } catch {
            // no-op: element state not available for this element type
        }
    } catch (e) {
        if (e instanceof errors.TimeoutError) {
            states = stateEnum.detached;
        } else {
            logger.error(e);
            throw e;
        }
    }
    return jsonResponse(JSON.stringify(states), 'Returned state.');
}

export async function getStyle(request: pb.Request_ElementStyle, state: PlaywrightState): Promise<pb.Response_Json> {
    const selector = request.selector;
    const option = {
        styleKey: request.styleKey || null,
        pseudoElement: request.pseudo || null,
    };
    const strictMode = request.strict;

    logger.info('Getting css of element on page');
    const locator = await findLocator(state, selector, strictMode, true);
    const result = await locator.evaluate((element: Element, option) => {
        const cssStyleDeclaration = window.getComputedStyle(element, option.pseudoElement);
        if (option.styleKey) {
            return cssStyleDeclaration.getPropertyValue(option.styleKey);
        } else {
            return Object.fromEntries(
                Array.from(cssStyleDeclaration).map((key) => [key, cssStyleDeclaration.getPropertyValue(key)]),
            );
        }
    }, option);
    return jsonResponse(JSON.stringify(result), 'Style get successfully.');
}

export async function getViewportSize(page: Page): Promise<pb.Response_Json> {
    const result = page.viewportSize();
    return jsonResponse(JSON.stringify(result), 'View port size received successfully from page.');
}

export async function getBoundingBox(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Json> {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, true);
    const boundingBox = await locator.boundingBox();
    return jsonResponse(JSON.stringify(boundingBox), 'Got bounding box successfully.');
}

export async function getPageSource(page: Page): Promise<pb.Response_Json[]> {
    const result = await page.content();
    logger.info(result);
    const body = JSON.stringify(result);
    const responseChunks = [];
    const bodyChunks = splitUtf8ByMaxBytes(body, MAX_RESPONSE_CHUNK_BYTES);
    if (bodyChunks.length > 1) {
        for (let i = 0; i < bodyChunks.length; i++) {
            const chunk = bodyChunks[i];
            const response = jsonResponse('{}', `Page source obtained, chunk ${i}`, chunk);
            responseChunks.push(response);
        }
    } else {
        const response = jsonResponse('{}', 'Page source obtained successfully.', body);
        responseChunks.push(response);
    }
    return responseChunks;
}

export async function getTableCellIndex(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Int> {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, true);
    const element = await locator.elementHandle();
    exists(element, 'Locator did not resolve to elementHandle.');
    const count = await element.evaluate((element) => {
        while (!['TD', 'TH'].includes(element.nodeName)) {
            const parent = element.parentElement;
            if (!parent) {
                throw Error('Selector does not select a table cell!');
            }
            element = parent;
        }
        return Array.prototype.indexOf.call(element.parentNode?.children, element);
    });
    return intResponse(count, `Cell index in row is ${count}.`);
}

export async function getTableRowIndex(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Int> {
    const selector = request.selector;
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, true);
    const element = await locator.elementHandle();
    exists(element, 'Locator did not resolve to elementHandle.');
    const count = await element.evaluate((element) => {
        let table_row = null;
        while (element.nodeName !== 'TABLE') {
            if (element.nodeName === 'TR') {
                table_row = element;
            }
            const parent = element.parentElement;
            if (!parent) {
                throw Error('Selector does not select a table cell!');
            }
            element = parent;
        }
        let rows = element.querySelectorAll(':scope > * > tr');
        if (rows.length == 0) {
            rows = element.querySelectorAll(':scope > tr');
        }
        if (rows.length == 0) {
            throw Error(
                `Table rows could not be found. ChildNodes are: ${Array.prototype.slice
                    .call(element.childNodes)
                    .map((e) => `${String(e.nodeName)}.${String(e.className)}`)
                    .join(', ')}`,
            );
        }
        return Array.prototype.indexOf.call(rows, table_row);
    });
    return intResponse(count, `Row index in table is ${count}.`);
}
