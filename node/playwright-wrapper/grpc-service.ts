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

import { AsyncResource } from 'node:async_hooks';

import { sendUnaryData, ServerReadableStream, ServerUnaryCall, ServerWritableStream } from '@grpc/grpc-js';
import { ServerSurfaceCall } from '@grpc/grpc-js/build/src/server-call';
import { Page } from 'playwright';

import { errorType, logger, runInRFContext } from './browser_logger';
import * as browserControl from './browser-control';
import * as clock from './clock';
import * as cookie from './cookie';
import * as credential from './credential';
import * as deviceDescriptors from './device-descriptors';
import * as evaluation from './evaluation';
import * as pb from './generated/playwright';
import * as getters from './getters';
import * as initScript from './init-script';
import * as interaction from './interaction';
import { class_async_logger } from './keyword-decorators';
import * as locatorHandler from './locator-handler';
import * as network from './network';
import * as pdf from './pdf';
import * as playwrightState from './playwright-state';
import { PlaywrightState } from './playwright-state';
import * as recorder from './recorder';
import { errorResponse, stringResponse } from './response-util';
import * as routeRules from './route-rules';
import * as selectorPicker from './selector-picker';

// The rpcs that do not act on the context active when they are called: they send the open trace
// groups themselves to the contexts they act on, or only read the library's bookkeeping. Every
// other rpc sends them to the active context.
const RPCS_WITHOUT_ACTIVE_TARGET = new Set<keyof typeof pb.PlaywrightService>([
    'closeAllBrowsers',
    'closeBrowser',
    'closeBrowserServer',
    'closeTraceGroup',
    'connectToBrowser',
    'getBrowserCatalog',
    'initializeExtension',
    'launchBrowserServer',
    'newBrowser',
    'newContext',
    'newPersistentContext',
    'openTraceGroup',
    'recorderPoll',
    'removeFailedPage',
    'selectorPickerPoll',
    'setRfContext',
    'stopTracing',
    'switchBrowser',
    'switchContext',
]);

// The rpcs that never touch a peer's state, so they neither create one nor run in its context.
const RPCS_WITHOUT_STATE = new Set<keyof typeof pb.PlaywrightService>([
    'getDevice',
    'getDevices',
    'health',
    'setPeerId',
]);

@class_async_logger
export class PlaywrightServer {
    constructor() {
        for (const rpc of Object.keys(pb.PlaywrightService) as (keyof typeof pb.PlaywrightService)[]) {
            const handler = (this as any)[rpc] as
                ((call: ServerSurfaceCall, ...rest: unknown[]) => unknown) | undefined;
            if (!handler || RPCS_WITHOUT_STATE.has(rpc)) continue;
            const targetsActiveContext = !RPCS_WITHOUT_ACTIVE_TARGET.has(rpc);
            (this as any)[rpc] = (call: ServerSurfaceCall, ...rest: unknown[]) => {
                const state = this.getState(call);
                return runInRFContext(state.rfContext, async () => {
                    const active = state.activeBrowser?.context;
                    if (targetsActiveContext && active) await state.traceGroups.target(active.tracer);
                    return handler.call(this, call, ...rest);
                });
            };
        }
    }

    private states: { [peer: string]: PlaywrightState } = {};
    peerMap: { [peer: string]: string } = {};

    private createState = (key: string): PlaywrightState => {
        if (!(key in this.states)) {
            this.states[key] = new PlaywrightState();
        }
        return this.states[key];
    };

    private getState = (peer: ServerSurfaceCall): PlaywrightState => {
        const mapPeer = this.peerMap[peer.getPeer()];
        if (mapPeer) {
            return this.createState(mapPeer);
        } else {
            this.peerMap[peer.getPeer()] = peer.getPeer();
            const p = peer.getPeer();
            return this.createState(p);
        }
    };
    private getActiveBrowser = (peer: ServerSurfaceCall) => this.getState(peer).getActiveBrowser();
    private getActiveContext = (peer: ServerSurfaceCall) => this.getState(peer).getActiveContext();
    private getActivePage = (peer: ServerSurfaceCall) => {
        const page = this.getState(peer).getActivePage();
        if (!page) throw Error('No page open.');
        return page;
    };

    private wrapping = <T, K>(
        func: (request: T, state: PlaywrightState) => Promise<K>,
    ): ((call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => Promise<void>) => {
        return async (call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => {
            try {
                const request = call.request;
                if (request === null) throw Error('No request');
                logger.info({ event_kind: 'grpc', action: func.name, status: 'started' });
                const response = await func(request, this.getState(call));
                logger.info({ event_kind: 'grpc', action: func.name, status: 'succeeded' });
                callback(null, response);
            } catch (e) {
                logger.info({ event_kind: 'grpc', action: func.name, status: 'failed' });
                callback(errorResponse(e), null);
            }
        };
    };

    private wrappingDebug = <T, K>(
        func: (request: T, state: PlaywrightState) => Promise<K>,
    ): ((call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => Promise<void>) => {
        return async (call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => {
            try {
                const request = call.request;
                if (request === null) throw Error('No request');
                logger.debug({ event_kind: 'grpc', action: func.name, status: 'started' });
                const response = await func(request, this.getState(call));
                logger.debug({ event_kind: 'grpc', action: func.name, status: 'succeeded' });
                callback(null, response);
            } catch (e) {
                logger.debug({ event_kind: 'grpc', action: func.name, status: 'failed' });
                callback(errorResponse(e), null);
            }
        };
    };

    private wrappingState = <T, K>(
        func: (state: PlaywrightState) => Promise<K>,
    ): ((call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => Promise<void>) => {
        return async (call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => {
            try {
                logger.info({ event_kind: 'grpc', action: func.name, status: 'started' });
                const response = await func(this.getState(call));
                logger.info({ event_kind: 'grpc', action: func.name, status: 'succeeded' });
                callback(null, response);
            } catch (e) {
                logger.info({ event_kind: 'grpc', action: func.name, status: 'failed' });
                callback(errorResponse(e), null);
            }
        };
    };

    private wrappingPage = <T, K>(
        func: (request: T, page: Page) => Promise<K>,
    ): ((call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => Promise<void>) => {
        return async (call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => {
            try {
                const request = call.request;
                if (request === null) throw Error('No request');
                logger.info({ event_kind: 'grpc', action: func.name, status: 'started' });
                const response = await func(request, this.getActivePage(call));
                logger.info({ event_kind: 'grpc', action: func.name, status: 'succeeded' });
                callback(null, response);
            } catch (e) {
                logger.info({ event_kind: 'grpc', action: func.name, status: 'failed' });
                callback(errorResponse(e), null);
            }
        };
    };

    private wrappingStatePage = <T, K>(
        func: (request: T, state: PlaywrightState, page: Page) => Promise<K>,
    ): ((call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => Promise<void>) => {
        return async (call: ServerUnaryCall<T, K>, callback: sendUnaryData<K>) => {
            try {
                const request = call.request;
                if (request === null) throw Error('No request');
                logger.info({ event_kind: 'grpc', action: func.name, status: 'started' });
                const response = await func(request, this.getState(call), this.getActivePage(call));
                logger.info({ event_kind: 'grpc', action: func.name, status: 'succeeded' });
                callback(null, response);
            } catch (e) {
                logger.info({ event_kind: 'grpc', action: func.name, status: 'failed' });
                callback(errorResponse(e), null);
            }
        };
    };

    initializeExtension = this.wrapping(playwrightState.initializeExtension);

    async callExtensionKeyword(call: ServerWritableStream<pb.Request_KeywordCall, pb.Response_Json>): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const results = await playwrightState.extensionKeywordCall(request, call, this.getState(call));
            for (const result of results) {
                call.write(result);
            }
        } catch (e) {
            logger.error(
                { event_kind: 'internal_error', status: 'failed', error_type: errorType(e) },
                'Error in callExtensionKeyword',
            );
            call.emit('error', errorResponse(e));
        }
        call.end();
    }

    closeBrowser = this.wrappingState(playwrightState.closeBrowser);
    closeBrowserServer = this.wrapping(playwrightState.closeBrowserServer);
    closeAllBrowsers = this.wrappingState(playwrightState.closeAllBrowsers);
    closeContext = this.wrapping(playwrightState.closeContext);
    closePage = this.wrapping(playwrightState.closePage);
    removeFailedPage = this.wrapping(playwrightState.removeFailedPage);
    openTraceGroup = this.wrapping(playwrightState.openTraceGroup);
    closeTraceGroup = this.wrapping(playwrightState.closeTraceGroup);
    startTracing = this.wrapping(playwrightState.startTracing);
    stopTracing = this.wrapping(playwrightState.stopTracing);
    setRfContext = this.wrappingDebug(playwrightState.setRFContext);
    getBrowserCatalog = this.wrapping(playwrightState.getBrowserCatalog);
    getConsoleLog = this.wrapping(playwrightState.getConsoleLog);
    getErrorMessages = this.wrapping(playwrightState.getErrorMessages);
    addCookie = this.wrapping(cookie.addCookie);
    getCookies = this.wrapping(cookie.getCookies);
    deleteAllCookies = this.wrapping(cookie.deleteAllCookies);

    async switchPage(
        call: ServerUnaryCall<pb.Request_IdWithTimeout, pb.Response_String>,
        callback: sendUnaryData<pb.Response_String>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const response = await playwrightState.switchPage(request, this.getActiveBrowser(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async switchContext(
        call: ServerUnaryCall<pb.Request_Index, pb.Response_String>,
        callback: sendUnaryData<pb.Response_String>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const response = await playwrightState.switchContext(request, this.getState(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async saveStorageState(
        call: ServerUnaryCall<pb.Request_StorageState, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const response = await playwrightState.saveStorageState(request, this.getActiveBrowser(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async setStorageState(
        call: ServerUnaryCall<pb.Request_SetStorageState, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const response = await playwrightState.setStorageState(request, this.getActiveBrowser(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    switchBrowser = this.wrapping(playwrightState.switchBrowser);
    newPage = this.wrapping(playwrightState.newPage);
    newContext = this.wrapping(playwrightState.newContext);
    newBrowser = this.wrapping(playwrightState.newBrowser);
    startCoverage = this.wrapping(playwrightState.startCoverage);
    stopCoverage = this.wrapping(playwrightState.stopCoverage);
    mergeCoverage = this.wrapping(playwrightState.mergeCoverage);
    launchBrowserServer = this.wrapping(playwrightState.launchBrowserServer);
    newPersistentContext = this.wrapping(playwrightState.newPersistentContext);
    connectToBrowser = this.wrapping(playwrightState.connectToBrowser);
    goTo = this.wrappingPage(browserControl.goTo);
    pdf = this.wrapping(pdf.savePageAsPdf);
    emulateMedia = this.wrapping(pdf.emulateMedia);

    goBack = this.wrappingPage(browserControl.goBack);
    goForward = this.wrappingPage(browserControl.goForward);

    takeScreenshot = this.wrapping(browserControl.takeScreenshot);
    getBoundingBox = this.wrapping(getters.getBoundingBox);
    ariaSnapShot = this.wrappingStatePage(getters.getAriaSnapshot);

    async getPageSource(call: ServerWritableStream<pb.Request_Empty, pb.Response_Json>): Promise<void> {
        try {
            const results = await getters.getPageSource(this.getActivePage(call));
            for (const result of results) {
                call.write(result);
            }
        } catch (e) {
            call.emit('error', errorResponse(e));
        }
        call.end();
    }

    async setTimeout(
        call: ServerUnaryCall<pb.Request_Timeout, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const response = await browserControl.setTimeout(request, this.getActiveBrowser(call)?.context?.c);
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async getTitle(
        call: ServerUnaryCall<pb.Request_Empty, pb.Response_String>,
        callback: sendUnaryData<pb.Response_String>,
    ): Promise<void> {
        try {
            const response = await getters.getTitle(this.getActivePage(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async getUrl(
        call: ServerUnaryCall<pb.Request_Empty, pb.Response_String>,
        callback: sendUnaryData<pb.Response_String>,
    ): Promise<void> {
        try {
            const response = await getters.getUrl(this.getActivePage(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    getElementCount = this.wrapping(getters.getElementCount);
    getSelectContent = this.wrapping(getters.getSelectContent);
    getDomProperty = this.wrapping(getters.getDomProperty);
    getText = this.wrapping(getters.getText);
    getBoolProperty = this.wrapping(getters.getBoolProperty);
    getElementAttribute = this.wrapping(getters.getElementAttribute);
    getElementStates = this.wrapping(getters.getElementStates);
    getStyle = this.wrapping(getters.getStyle);
    getTableCellIndex = this.wrapping(getters.getTableCellIndex);
    getTableRowIndex = this.wrapping(getters.getTableRowIndex);
    scrollToElement = this.wrapping(interaction.scrollToElement);

    async getViewportSize(
        call: ServerUnaryCall<pb.Request_Empty, pb.Response_Json>,
        callback: sendUnaryData<pb.Response_Json>,
    ): Promise<void> {
        try {
            const response = await getters.getViewportSize(this.getActivePage(call));
            callback(null, response);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    selectOption = this.wrapping(interaction.selectOption);
    executePlaywright = this.wrapping(browserControl.executePlaywright);
    grantPermissions = this.wrapping(browserControl.grantPermissions);
    clearPermissions = this.wrapping(browserControl.clearPermissions);
    deselectOption = this.wrapping(interaction.deSelectOption);
    typeText = this.wrapping(interaction.typeText);
    fillText = this.wrapping(interaction.fillText);
    clearText = this.wrapping(interaction.clearText);
    press = this.wrapping(interaction.press);
    click = this.wrapping(interaction.click);
    addLocatorHandlerCustom = this.wrapping(locatorHandler.addLocatorHandlerCustom);
    removeLocatorHandler = this.wrapping(locatorHandler.removeLocatorHandler);
    tap = this.wrapping(interaction.tap);
    hover = this.wrapping(interaction.hover);
    focus = this.wrapping(interaction.focus);
    blur = this.wrapping(interaction.blur);
    checkCheckbox = this.wrapping(interaction.checkCheckbox);
    uncheckCheckbox = this.wrapping(interaction.uncheckCheckbox);
    getElement = this.wrapping(evaluation.getElement);
    getElements = this.wrapping(evaluation.getElements);
    getByX = this.wrapping(evaluation.getByX);
    addStyleTag = this.wrapping(evaluation.addStyleTag);
    addScriptTag = this.wrapping(evaluation.addScriptTag);
    addContextInitScript = this.wrapping(initScript.addContextInitScript);
    addPageInitScript = this.wrapping(initScript.addPageInitScript);
    addContextRoute = this.wrapping(routeRules.addContextRoute);
    addPageRoute = this.wrapping(routeRules.addPageRoute);
    removeRouteRule = this.wrapping(routeRules.removeRouteRule);
    removeAllRouteRules = this.wrapping(routeRules.removeAllRouteRules);
    setTime = this.wrapping(clock.setTime);
    clockResume = this.wrapping(clock.clockResume);
    clockPauseAt = this.wrapping(clock.clockPauseAt);
    advanceClock = this.wrapping(clock.advanceClock);
    waitForElementsState = this.wrapping(evaluation.waitForElementState);
    async waitForRequest(call: ServerWritableStream<pb.Request_HttpCapture, pb.Response_Json>): Promise<void> {
        await this.streamMessages(call, network.waitForRequest, () => this.getActivePage(call));
    }

    async waitForResponse(call: ServerWritableStream<pb.Request_HttpCapture, pb.Response_Json>): Promise<void> {
        await this.streamMessages(call, network.waitForResponse, () => this.getActivePage(call));
    }

    async httpRequest(call: ServerWritableStream<pb.Request_HttpRequest, pb.Response_Json>): Promise<void> {
        await this.streamMessages(call, network.httpRequest, () => this.getActivePage(call));
    }

    async sendApiRequest(call: ServerWritableStream<pb.Request_ApiRequest, pb.Response_Json>): Promise<void> {
        await this.streamMessages(call, network.sendApiRequest, () => this.getActiveContext(call));
    }

    private async streamMessages<T, S>(
        call: ServerWritableStream<T, pb.Response_Json>,
        capture: (
            request: T,
            target: S,
            send: (message: pb.Response_Json) => void,
            signal: AbortSignal,
        ) => Promise<pb.Response_Json[]>,
        target: () => S,
    ): Promise<void> {
        const controller = new AbortController();
        const onCancelled = AsyncResource.bind(() => controller.abort());
        if (call.cancelled) {
            controller.abort();
        } else {
            call.on('cancelled', onCancelled);
        }
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            if (controller.signal.aborted) {
                logger.info({ event_kind: 'grpc', action: capture.name, status: 'cancelled' });
                return;
            }
            logger.info({ event_kind: 'grpc', action: capture.name, status: 'started' });
            const results = await capture(
                request,
                target(),
                (message) => {
                    if (controller.signal.aborted) return;
                    if (message.log) logger.info(`Sending ${message.log}`);
                    call.write(message);
                },
                controller.signal,
            );
            if (controller.signal.aborted) {
                logger.info({ event_kind: 'grpc', action: capture.name, status: 'cancelled' });
                return;
            }
            logger.info({ event_kind: 'grpc', action: capture.name, status: 'succeeded' });
            for (const result of results) {
                if (controller.signal.aborted) return;
                if (result.log) logger.info(`Sending ${result.log}`);
                call.write(result);
            }
        } catch (e) {
            if (controller.signal.aborted) {
                logger.info({ event_kind: 'grpc', action: capture.name, status: 'cancelled' });
                return;
            }
            logger.info({ event_kind: 'grpc', action: capture.name, status: 'failed' });
            call.emit('error', errorResponse(e));
        } finally {
            call.off?.('cancelled', onCancelled);
            if (!call.cancelled) {
                call.end();
            }
        }
    }

    waitForNavigation = this.wrappingPage(network.waitForNavigation);
    waitForPageLoadState = this.wrappingPage(network.WaitForPageLoadState);
    getDownloadState = this.wrapping(network.getDownloadState);
    cancelDownload = this.wrapping(network.cancelDownload);

    async waitForFunction(
        call: ServerUnaryCall<pb.Request_WaitForFunctionOptions, pb.Response_Json>,
        callback: sendUnaryData<pb.Response_Json>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await evaluation.waitForFunction(request, this.getState(call), this.getActivePage(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async waitForDownload(call: ServerWritableStream<pb.Request_DownloadOptions, pb.Response_Json>): Promise<void> {
        await this.streamMessages(call, network.waitForDownload, () => ({
            state: this.getState(call),
            page: this.getActivePage(call),
        }));
    }

    evaluateJavascript = this.wrappingStatePage(evaluation.evaluateJavascript);

    async health(
        call: ServerUnaryCall<pb.Request_Empty, pb.Response_String>,
        callback: sendUnaryData<pb.Response_String>,
    ): Promise<void> {
        // The process id lets the library tell its own process from another one
        // that took the port it was started on.
        callback(null, { body: `OK ${process.pid}`, log: '' });
    }

    highlightElements = this.wrapping(evaluation.highlightElements);
    download = this.wrapping(evaluation.download);
    setViewportSize = this.wrappingPage(browserControl.setViewportSize);

    async getDevice(
        call: ServerUnaryCall<pb.Request_Device, pb.Response_Json>,
        callback: sendUnaryData<pb.Response_Json>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = deviceDescriptors.getDevice(request);
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }
    async getDevices(
        call: ServerUnaryCall<pb.Request_Empty, pb.Response_Json>,
        callback: sendUnaryData<pb.Response_Json>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = deviceDescriptors.getDevices();
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async uploadFileBySelector(
        call: ServerReadableStream<pb.Request_FileBySelector, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        let buffer = '';
        let lastRequest: pb.Request_FileBySelector | undefined;
        // Stream events arrive outside this call's context; bind them so their log lines carry it.
        call.on(
            'data',
            AsyncResource.bind((request: pb.Request_FileBySelector) => {
                void (async () => {
                    try {
                        logger.info(`Reading multiplepart uploadFileBySelector`);
                        const newBuffer = request.buffer;
                        buffer += newBuffer;
                        lastRequest = request;
                    } catch (e) {
                        callback(errorResponse(e), null);
                    }
                })();
            }),
        );
        call.on(
            'error',
            AsyncResource.bind((e: Error) => {
                logger.error(
                    { event_kind: 'internal_error', status: 'failed', error_type: errorType(e) },
                    'Stream error in uploadFileBySelector',
                );
                callback(errorResponse(e), null);
            }),
        );
        call.on(
            'end',
            AsyncResource.bind(() => {
                void (async () => {
                    try {
                        if (!lastRequest) {
                            callback(errorResponse(new Error('No data received for uploadFileBySelector')), null);
                            return;
                        }
                        const finalRequest = { ...lastRequest, buffer };
                        const result = await interaction.uploadFileBySelector(finalRequest, this.getState(call));
                        callback(null, result);
                    } catch (e) {
                        callback(errorResponse(e), null);
                    }
                })();
            }),
        );
    }

    async uploadFile(call: ServerWritableStream<pb.Request_FilePath, pb.Response_Json>): Promise<void> {
        await this.streamMessages(call, interaction.uploadFile, () => this.getActivePage(call));
    }
    handleAlert = this.wrappingPage(interaction.handleAlert);
    waitForAlerts = this.wrappingPage(interaction.waitForAlerts);
    mouseMove = this.wrappingPage(interaction.mouseMove);
    mouseWheel = this.wrappingPage(interaction.mouseWheel);
    mouseButton = this.wrappingPage(interaction.mouseButton);
    keyboardKey = this.wrappingPage(interaction.keyboardKey);
    keyboardInput = this.wrappingPage(interaction.keyboardInput);

    async setOffline(
        call: ServerUnaryCall<pb.Request_Bool, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await browserControl.setOffline(request, this.getActiveContext(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async setGeolocation(
        call: ServerUnaryCall<pb.Request_Json, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await browserControl.setGeolocation(request, this.getActiveContext(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    reload = this.wrappingPage(browserControl.reload);
    setContextExtraHttpHeaders = this.wrapping(browserControl.setContextExtraHttpHeaders);
    setPageExtraHttpHeaders = this.wrapping(browserControl.setPageExtraHttpHeaders);
    setHttpCredentials = this.wrapping(browserControl.setHttpCredentials);

    async setPeerId(
        call: ServerUnaryCall<pb.Request_Index, pb.Response_String>,
        callback: sendUnaryData<pb.Response_String>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const oldPeer = this.peerMap[call.getPeer()];
            this.peerMap[call.getPeer()] = request.index;
            callback(null, stringResponse(oldPeer, 'Successfully overrode peer id'));
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async createCredential(
        call: ServerUnaryCall<pb.Request_CreateCredential, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await credential.createCredential(request, this.getActiveContext(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async installCredential(
        call: ServerUnaryCall<pb.Request_Empty, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await credential.installCredential(this.getActiveContext(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async getCredential(
        call: ServerUnaryCall<pb.Request_CredentialIdAndRpId, pb.Response_GetCredential>,
        callback: sendUnaryData<pb.Response_GetCredential>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await credential.getCredential(request, this.getActiveContext(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    async deleteCredential(
        call: ServerUnaryCall<pb.Request_CredentialIdAndRpId, pb.Response_Empty>,
        callback: sendUnaryData<pb.Response_Empty>,
    ): Promise<void> {
        try {
            const request = call.request;
            if (request === null) throw Error('No request');
            const result = await credential.deleteCredential(request, this.getActiveContext(call));
            callback(null, result);
        } catch (e) {
            callback(errorResponse(e), null);
        }
    }

    // Polled every 200 ms for a whole session: info logging would flood playwright-log.txt.
    recorderPoll = this.wrappingDebug(recorder.recorderPoll);

    recorderStop = this.wrapping(recorder.recorderStop);

    // Polled every 200 ms while a selector is picked, like recorderPoll.
    selectorPickerPoll = this.wrappingDebug(selectorPicker.selectorPickerPoll);

    selectorPickerStop = this.wrapping(selectorPicker.selectorPickerStop);
}
