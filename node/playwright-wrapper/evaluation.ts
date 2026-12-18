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

import { Frame, FrameLocator, Locator, Page } from 'playwright';

import { logger } from './browser_logger';
import * as pb from './generated/playwright';
import { _waitForDownload } from './network';
import { exists, findLocator } from './playwright-invoke';
import { PlaywrightState } from './playwright-state';
import {
    emptyWithLog,
    intResponse,
    jsonResponse,
    jsResponse,
    parseRegExpOrKeepString,
    stringResponse,
} from './response-util';
import { toPlaywrightSelector } from './selector-syntax';

/** Resolve a Locator and return the selector string Playwright built for it.
 */
export async function getElement(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_String> {
    const strictMode = request.strict;
    const selector = request.selector;
    const locator = await findLocator(state, selector, strictMode, true);
    await locator.waitFor({ state: 'attached' });

    // @ts-ignore
    return stringResponse(locator._selector, 'Locator found successfully.');
}

/** Resolve a list of Locators and return their selector strings. Each one can
 * be used as the first clause of another selector in RF keywords.
 */
export async function getElements(
    request: pb.Request_ElementSelector,
    state: PlaywrightState,
): Promise<pb.Response_Json> {
    const selector = request.selector;
    const locator = await findLocator(state, selector, false, false);
    logger.info(`Wait element to reach attached state.`);
    try {
        await locator.first().waitFor({ state: 'attached' });
    } catch (e) {
        logger.debug(`Attached state not reached, suppress error: ${String(e)}.`);
    }
    const allLocators = await locator.all();
    logger.info(`Found ${allLocators.length} elements.`);

    // @ts-ignore
    const allSelectors = allLocators.map((locator) => locator._selector);
    return jsonResponse(JSON.stringify(allSelectors), `Found ${allLocators.length} Locators successfully.`);
}

type AriaRole =
    | 'alert'
    | 'alertdialog'
    | 'application'
    | 'article'
    | 'banner'
    | 'blockquote'
    | 'button'
    | 'caption'
    | 'cell'
    | 'checkbox'
    | 'code'
    | 'columnheader'
    | 'combobox'
    | 'complementary'
    | 'contentinfo'
    | 'definition'
    | 'deletion'
    | 'dialog'
    | 'directory'
    | 'document'
    | 'emphasis'
    | 'feed'
    | 'figure'
    | 'form'
    | 'generic'
    | 'grid'
    | 'gridcell'
    | 'group'
    | 'heading'
    | 'img'
    | 'insertion'
    | 'link'
    | 'list'
    | 'listbox'
    | 'listitem'
    | 'log'
    | 'main'
    | 'marquee'
    | 'math'
    | 'meter'
    | 'menu'
    | 'menubar'
    | 'menuitem'
    | 'menuitemcheckbox'
    | 'menuitemradio'
    | 'navigation'
    | 'none'
    | 'note'
    | 'option'
    | 'paragraph'
    | 'presentation'
    | 'progressbar'
    | 'radio'
    | 'radiogroup'
    | 'region'
    | 'row'
    | 'rowgroup'
    | 'rowheader'
    | 'scrollbar'
    | 'search'
    | 'searchbox'
    | 'separator'
    | 'slider'
    | 'spinbutton'
    | 'status'
    | 'strong'
    | 'subscript'
    | 'superscript'
    | 'switch'
    | 'tab'
    | 'table'
    | 'tablist'
    | 'tabpanel'
    | 'term'
    | 'textbox'
    | 'time'
    | 'timer'
    | 'toolbar'
    | 'tooltip'
    | 'tree'
    | 'treegrid'
    | 'treeitem';

export async function getByX(request: pb.Request_GetByOptions, state: PlaywrightState): Promise<pb.Response_Json> {
    const strategy = request.strategy;
    const text = parseRegExpOrKeepString(request.text);
    const options = JSON.parse(request.options);
    const strictMode = request.strict;
    const allElements = request.all;
    const frameSelector = request.frameSelector;
    const activePage = state.getActivePage();
    exists(activePage, 'Could not find active page');
    let document: Page | FrameLocator = activePage;
    if (frameSelector.trim() === '>>>') {
        // A selector prefix of only `>>>` searches every frame: Playwright's
        // public frameLocator() without a selector.
        document = activePage.frameLocator();
    } else if (frameSelector) {
        document = activePage.frameLocator(toPlaywrightSelector(frameSelector, strictMode));
        if (!strictMode) {
            document = document.first();
        }
    }
    let locator: Locator;
    switch (strategy) {
        case 'AltText': {
            locator = document.getByAltText(text, options);
            break;
        }
        case 'Label': {
            locator = document.getByLabel(text, options);
            break;
        }
        case 'Placeholder': {
            locator = document.getByPlaceholder(text, options);
            break;
        }
        case 'Role': {
            if (options?.name) {
                options.name = parseRegExpOrKeepString(options.name);
            }
            locator = document.getByRole(text as AriaRole, options);
            break;
        }
        case 'TestId': {
            locator = document.getByTestId(text);
            break;
        }
        case 'Text': {
            locator = document.getByText(text, options);
            break;
        }
        case 'Title': {
            locator = document.getByTitle(text, options);
            break;
        }
        default: {
            throw new Error(`Strategy ${strategy} not supported.`);
        }
    }
    if (!allElements) {
        if (!strictMode) {
            locator = locator.first();
        }
        await locator.waitFor({ state: 'attached' });

        // @ts-ignore
        return jsonResponse(JSON.stringify(locator._selector), 'Locator found successfully.');
    }
    let allSelectors: string[] = [];
    try {
        await locator.first().waitFor({ state: 'attached' });

        // @ts-ignore
        allSelectors = await locator.all().then((locators) => locators.map((loc) => loc._selector));
    } catch (e) {
        logger.debug(`Attached state not reached, suppress error: ${String(e)}.`);
    }
    return jsonResponse(JSON.stringify(allSelectors), `${allSelectors.length} locators found successfully.`);
}

const tryToTransformStringToFunction = (str: string): string | (() => unknown) => {
    try {
        // eslint-disable-next-line @typescript-eslint/no-implied-eval
        return new Function('return ' + str)();
    } catch (ignored) {
        logger.debug(`Failed to transform string to function: ${String(ignored)}`);
        return str;
    }
};

export async function evaluateJavascript(
    request: pb.Request_EvaluateAll,
    state: PlaywrightState,
    page: Page,
): Promise<pb.Response_JavascriptExecutionResult> {
    const selector = request.selector;
    const script = tryToTransformStringToFunction(request.script);
    const strictMode = request.strict;
    const arg = JSON.parse(request.arg);
    const allElements = request.allElements;

    async function getJSResult() {
        if (selector !== '') {
            const locator = await findLocator(state, selector, strictMode, !allElements);
            if (allElements) {
                return await locator.evaluateAll(script, arg);
            }
            return await locator.evaluate(script, arg);
        }
        return await page.evaluate(script, arg);
    }

    return jsResponse((await getJSResult()) as string, 'JavaScript executed successfully.');
}

export async function waitForElementState(
    request: pb.Request_ElementSelectorWithOptions,
    state: PlaywrightState,
): Promise<pb.Response_Empty> {
    const selector = request.selector;
    const { state: elementState, timeout } = JSON.parse(request.options);
    const strictMode = request.strict;
    const locator = await findLocator(state, selector, strictMode, true);
    if (
        elementState === 'detached' ||
        elementState === 'attached' ||
        elementState === 'hidden' ||
        elementState === 'visible'
    ) {
        await locator.waitFor({ state: elementState, timeout: timeout });
    } else if (elementState === 'stable') {
        const effectiveTimeout = typeof timeout === 'number' && timeout > 0 ? timeout : undefined;
        const deadline = effectiveTimeout !== undefined ? performance.now() + effectiveTimeout : undefined;
        const remainingTimeout = (): number | undefined => {
            if (deadline === undefined) {
                return undefined;
            }
            const remaining = deadline - performance.now();
            if (remaining <= 0) {
                throw new Error(
                    `Timeout ${effectiveTimeout}ms exceeded while waiting for element ${selector} to be stable.`,
                );
            }
            return Math.ceil(remaining);
        };
        await locator.waitFor({ state: 'visible', timeout: effectiveTimeout });
        const element = await locator.elementHandle({ timeout: remainingTimeout() });
        try {
            await element.waitForElementState('stable', { timeout: remainingTimeout() });
            if (!(await element.isVisible())) {
                throw new Error(`Element ${selector} became hidden while waiting for it to be stable.`);
            }
        } finally {
            await element.dispose();
        }
    } else {
        const element = await locator.elementHandle({ timeout: timeout });
        await element?.waitForElementState(elementState, { timeout: timeout });
    }
    return emptyWithLog(`Waited for Element with selector ${selector} at state ${elementState}`);
}

export async function waitForFunction(
    request: pb.Request_WaitForFunctionOptions,
    state: PlaywrightState,
    page: Page,
): Promise<pb.Response_Json> {
    const script = tryToTransformStringToFunction(request.script);
    const selector = request.selector;
    const options = JSON.parse(request.options);
    const strictMode = request.strict;
    logger.info(`unparsed args: ${request.script}, ${request.selector}, ${request.options}`);

    let elem;
    if (selector) {
        const locator = await findLocator(state, selector, strictMode, true);
        elem = await locator.elementHandle();
    }

    // TODO: This might behave weirdly if element selector points to a different page
    const result = await page.waitForFunction(script, elem, options);
    return jsonResponse(JSON.stringify(await result.jsonValue()), 'Wait For Function completed successfully.');
}

async function tagFrame(
    request: { frameSelector?: string | undefined; strict: boolean },
    state: PlaywrightState,
    page: Page,
): Promise<Frame> {
    if (request.frameSelector === undefined) return page.mainFrame();
    const locator = await findLocator(state, request.frameSelector, request.strict, true);
    const element = await locator.elementHandle();
    try {
        const frame = await element.ownerFrame();
        exists(frame, `No frame found for frame_selector ${request.frameSelector}.`);
        return frame;
    } finally {
        await element.dispose();
    }
}

export async function addStyleTag(request: pb.Request_StyleTag, state: PlaywrightState): Promise<pb.Response_Empty> {
    const page = state.getActivePage();
    exists(page, 'Tried to add a style tag, but no page was open.');
    const frame = await tagFrame(request, state, page);
    await frame.addStyleTag({ content: request.content, url: request.url });
    return emptyWithLog(`Added style tag to ${frame === page.mainFrame() ? 'the active page' : frame.url()}.`);
}

export async function addScriptTag(request: pb.Request_ScriptTag, state: PlaywrightState): Promise<pb.Response_Empty> {
    const page = state.getActivePage();
    exists(page, 'Tried to add a script tag, but no page was open.');
    const frame = await tagFrame(request, state, page);
    await frame.addScriptTag({ content: request.content, url: request.url, type: request.type });
    return emptyWithLog(`Added script tag to ${frame === page.mainFrame() ? 'the active page' : frame.url()}.`);
}

export async function highlightElements(
    request: pb.Request_ElementSelectorWithDuration,
    state: PlaywrightState,
): Promise<pb.Response_Int> {
    const selector = request.selector;
    const duration = request.duration;
    const width = request.width;
    const style = request.style;
    const color = request.color;
    const strictMode = request.strict;
    const mode = request.mode;
    const count = await highlightAll(
        selector,
        duration,
        width,
        style,
        color,
        strictMode,
        state,
        mode as 'border' | 'playwright' | 'both',
    );
    const message = duration ? `Highlighted ${count} elements for ${duration} ms.` : `Highlighting ${count} elements`;
    return intResponse(count, message);
}

type EvaluationOptions = {
    dur: number;
    wdt: string;
    stl: string;
    clr: string;
};

// Playwright draws its highlight in the next animation frame, and Firefox can
// take a screenshot before that. A background page throttles animation frames,
// so the wait is bounded.
const MAX_PAINT_WAIT_MS = 100;
// How long to wait for the highlighted element itself, which may just have gone.
const PAINT_ELEMENT_TIMEOUT_MS = 1000;
// The page's timers and animation frames never fire while a Playwright clock is
// paused, and the evaluate timeout only bounds finding the element, so Node
// bounds the whole wait.
const PAINT_WAIT_DEADLINE_MS = PAINT_ELEMENT_TIMEOUT_MS + MAX_PAINT_WAIT_MS;

async function highlightPainted(locator: Locator): Promise<void> {
    let deadline: NodeJS.Timeout | undefined;
    const pastDeadline = new Promise<void>((resolve) => {
        deadline = setTimeout(() => {
            logger.info('Highlight paint not awaited: the page did not answer in time');
            resolve();
        }, PAINT_WAIT_DEADLINE_MS);
    });
    try {
        await Promise.race([pageHasPainted(locator), pastDeadline]);
    } finally {
        clearTimeout(deadline);
    }
}

async function pageHasPainted(locator: Locator): Promise<void> {
    await locator
        .first()
        .evaluate(
            (_element, maxWait) =>
                new Promise<void>((resolve) => {
                    const timer = setTimeout(resolve, maxWait);
                    requestAnimationFrame(() =>
                        requestAnimationFrame(() => {
                            clearTimeout(timer);
                            resolve();
                        }),
                    );
                }),
            MAX_PAINT_WAIT_MS,
            { timeout: PAINT_ELEMENT_TIMEOUT_MS },
        )
        .catch((error: unknown) => logger.info(`Highlight paint not awaited: ${String(error)}`));
}

export async function highlightAll(
    selector: string,
    duration: number,
    width: string,
    style: string,
    color: string,
    strictMode: boolean,
    state: PlaywrightState,
    mode: 'border' | 'playwright' | 'both' = 'border',
): Promise<number> {
    const locator = await findLocator(state, selector, strictMode, false);
    let count: number;
    try {
        count = await locator.count();
    } catch (e) {
        logger.info(e);
        return 0;
    }
    if (selector === 'ROBOT_FRAMEWORK_BROWSER_NO_SET') {
        logger.info(`Dispose all highlights because ROBOT_FRAMEWORK_BROWSER_NO_SET selector was used.`);
        await state.highlightDisposableCache.disposeAll();
        return 0;
    }
    logger.info(`Locator count is ${count}`);
    if (['playwright', 'both'].includes(mode)) {
        const highlight = await locator.highlight();
        if (count > 0) await highlightPainted(locator);
        if (duration === 0) {
            logger.info(`Adding highlight to cache without timeout, it will be disposed later.`);
            state.highlightDisposableCache.add(highlight);
        }
        if (duration !== 0) {
            setTimeout(() => {
                logger.info(`Disposing highlight after ${duration} ms.`);
                void highlight.dispose();
            }, duration);
        }
        if (mode === 'playwright') {
            return count;
        }
    }
    await locator.evaluateAll(
        (elements: Array<Element>, options: EvaluationOptions) => {
            elements.forEach((e: Element) => {
                const d = document.createElement('div');
                d.className = 'robotframework-browser-highlight';
                d.appendChild(document.createTextNode(''));
                d.style.position = 'fixed';
                const rect = e.getBoundingClientRect();
                d.style.zIndex = '2147483647';
                d.style.top = `calc(${rect.top}px - ${options?.wdt ?? '1px'})`;
                d.style.left = `calc(${rect.left}px - ${options?.wdt ?? '1px'})`;
                d.style.width = `${rect.width}px`;
                d.style.height = `${rect.height}px`;
                d.style.border = `${options?.wdt ?? '1px'} ${options?.stl ?? `dotted`} ${options?.clr ?? `blue`}`;
                d.style.boxSizing = 'content-box';
                document.body.appendChild(d);
                if (options?.dur !== 0) {
                    setTimeout(() => {
                        d.remove();
                    }, options?.dur ?? 5000);
                }
            });
        },
        { dur: duration, wdt: width, stl: style, clr: color },
    );
    return count;
}

export async function download(request: pb.Request_DownloadOptions, state: PlaywrightState): Promise<pb.Response_Json> {
    const browserState = state.activeBrowser;
    if (browserState === undefined) {
        throw new Error('Download requires an active browser');
    }
    const context = browserState.context;
    if (context === undefined) {
        throw new Error('Download requires an active context');
    }
    if (!(context.options?.acceptDownloads ?? false)) {
        throw new Error('Context acceptDownloads is false');
    }
    const page = state.getActivePage();
    if (page === undefined) {
        throw new Error('Download requires an active page');
    }
    const urlString = request.url;
    const saveAs = request.path;
    const downloadTimeout = request.downloadTimeout;
    const waitForFinish = request.waitForFinish;
    const fromUrl = page.url();
    if (fromUrl === 'about:blank') {
        throw new Error('Download requires that the page has been navigated to an url');
    }
    const script = (urlString: string): Promise<string | void> => {
        return fetch(urlString)
            .then((resp) => {
                return resp.blob();
            })
            .then((blob) => {
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.style.display = 'none';
                a.href = url;
                a.download = urlString;
                document.body.appendChild(a);
                a.click();
                window.URL.revokeObjectURL(url);
                return a.download;
            });
    };
    logger.info(`Starting download from ${urlString} to ${saveAs}`);
    const [downloadInfo] = await Promise.all([
        _waitForDownload(page, state, saveAs, downloadTimeout, waitForFinish),
        page.evaluate(script, urlString),
    ]);
    return downloadInfo;
}
