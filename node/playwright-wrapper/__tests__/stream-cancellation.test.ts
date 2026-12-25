/// <reference types="jest" />

import { EventEmitter } from 'node:events';

import { beforeEach, describe, expect, it } from '@jest/globals';

jest.mock('../browser_logger', () => {
    const actual = jest.requireActual<typeof import('../browser_logger')>('../browser_logger');
    return { ...actual, logger: { info: jest.fn(), error: jest.fn() } };
});
jest.mock('uuid', () => ({ v4: jest.fn().mockReturnValue('mock-uuid') }));
jest.mock('monocart-coverage-reports', () => ({ CoverageReport: jest.fn() }));

import { PlaywrightServer } from '../grpc-service';
import { uploadFile } from '../interaction';
import { waitForDownload } from '../network';
import { BrowserState, PlaywrightState } from '../playwright-state';
import { RpcCancelledError } from '../rpc-cancellation';

function makeStreamCall(peer: string, request: unknown, cancelled = false) {
    const emitter = new EventEmitter() as EventEmitter & {
        request: unknown;
        cancelled: boolean;
        getPeer: () => string;
        write: jest.Mock;
        end: jest.Mock;
    };
    emitter.request = request;
    emitter.cancelled = cancelled;
    emitter.getPeer = () => peer;
    emitter.write = jest.fn();
    emitter.end = jest.fn();
    return emitter;
}

function attachActivePage(server: PlaywrightServer, peer: string, page: unknown) {
    const state: PlaywrightState = (server as any).getState({ getPeer: () => peer });
    const browser = new BrowserState({ browser: null, name: 'chromium', headless: true });
    browser.pushContext({
        c: {},
        id: 'context=1',
        tracer: { running: false },
        pageStack: [{ p: page, id: 'page=1', activeDownloads: new Map() }],
        options: {},
    } as any);
    state.browserStack.push(browser);
    return state;
}

describe('stream cancellation on uploadFile and waitForDownload', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('uploadFile does not attach a filechooser listener when signal is already aborted', async () => {
        const controller = new AbortController();
        controller.abort();
        const page = { waitForEvent: jest.fn() } as any;
        const sent: string[] = [];

        await expect(
            uploadFile({ path: '/tmp/a.txt' }, page, (m) => sent.push(m.log), controller.signal),
        ).rejects.toBeInstanceOf(RpcCancelledError);

        expect(page.waitForEvent).not.toHaveBeenCalled();
        expect(sent).toEqual([]);
    });

    it('uploadFile stops waiting on abort and never sets files on a later chooser', async () => {
        const controller = new AbortController();
        let openChooser: (chooser: unknown) => void = () => {};
        const page = {
            waitForEvent: jest.fn(
                () =>
                    new Promise((resolve) => {
                        openChooser = resolve;
                    }),
            ),
        } as any;
        const sent: string[] = [];

        const promise = uploadFile({ path: '/tmp/a.txt' }, page, (m) => sent.push(m.log), controller.signal);
        expect(sent).toEqual(['Listening for file chooser']);

        controller.abort();
        await expect(promise).rejects.toBeInstanceOf(RpcCancelledError);

        const setFiles = jest.fn().mockResolvedValue(undefined);
        openChooser({ setFiles });
        await Promise.resolve();
        expect(setFiles).not.toHaveBeenCalled();
    });

    it('waitForDownload does not attach a download listener when signal is already aborted', async () => {
        const controller = new AbortController();
        controller.abort();
        const page = { waitForEvent: jest.fn() } as any;
        const sent: string[] = [];
        const state = { activeBrowser: { browser: {}, page: { activeDownloads: new Map() } } } as any;

        await expect(
            waitForDownload(
                { url: '', path: '', waitForFinish: false, downloadTimeout: 0 },
                { state, page },
                (m) => sent.push(m.log),
                controller.signal,
            ),
        ).rejects.toBeInstanceOf(RpcCancelledError);

        expect(page.waitForEvent).not.toHaveBeenCalled();
        expect(sent).toEqual([]);
    });

    it('waitForDownload stops waiting on abort and ignores a later download', async () => {
        const controller = new AbortController();
        let startDownload: (download: unknown) => void = () => {};
        const page = {
            waitForEvent: jest.fn(
                () =>
                    new Promise((resolve) => {
                        startDownload = resolve;
                    }),
            ),
        } as any;
        const activeDownloads = new Map();
        const state = { activeBrowser: { browser: {}, page: { activeDownloads } } } as any;
        const sent: string[] = [];

        const promise = waitForDownload(
            { url: '', path: '', waitForFinish: false, downloadTimeout: 0 },
            { state, page },
            (m) => sent.push(m.log),
            controller.signal,
        );
        expect(sent).toEqual(['Listening for download']);

        controller.abort();
        await expect(promise).rejects.toBeInstanceOf(RpcCancelledError);

        const saveAs = jest.fn().mockResolvedValue(undefined);
        startDownload({ suggestedFilename: () => 'later.txt', saveAs });
        await Promise.resolve();
        expect(saveAs).not.toHaveBeenCalled();
        expect(activeDownloads.size).toBe(0);
    });

    it('PlaywrightServer ends uploadFile immediately when the gRPC call is cancelled', async () => {
        const server = new PlaywrightServer();
        const peer = 'ipv4:127.0.0.1:50100';
        let openChooser: (chooser: unknown) => void = () => {};
        const page = {
            waitForEvent: jest.fn(
                () =>
                    new Promise((resolve) => {
                        openChooser = resolve;
                    }),
            ),
        };
        attachActivePage(server, peer, page);

        const call = makeStreamCall(peer, { path: '/tmp/a.txt' });
        const errors: unknown[] = [];
        call.on('error', (err) => errors.push(err));

        const running = server.uploadFile(call as any);
        await new Promise((resolve) => setImmediate(resolve));
        expect(call.write).toHaveBeenCalledTimes(1);

        call.cancelled = true;
        call.emit('cancelled');
        await running;

        expect(errors).toEqual([]);
        expect(call.listenerCount('cancelled')).toBe(0);

        const setFiles = jest.fn().mockResolvedValue(undefined);
        openChooser({ setFiles });
        await Promise.resolve();
        expect(setFiles).not.toHaveBeenCalled();
    });

    it('PlaywrightServer skips attaching listeners when the gRPC call is already cancelled', async () => {
        const server = new PlaywrightServer();
        const peer = 'ipv4:127.0.0.1:50101';
        const page = { waitForEvent: jest.fn() };
        attachActivePage(server, peer, page);

        const call = makeStreamCall(peer, { url: '', path: '', waitForFinish: false, downloadTimeout: 0 }, true);
        await server.waitForDownload(call as any);

        expect(page.waitForEvent).not.toHaveBeenCalled();
        expect(call.write).not.toHaveBeenCalled();
        expect(call.end).not.toHaveBeenCalled();
    });
});
