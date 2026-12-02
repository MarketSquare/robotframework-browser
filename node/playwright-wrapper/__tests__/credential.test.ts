import { beforeEach, describe, expect, it } from '@jest/globals';
import { BrowserContext } from 'playwright-core';

import { getCredential } from '../credential';
import { Request_CredentialIdAndRpId } from '../generated/playwright';

const NO_SET = 'ROBOT_FRAMEWORK_BROWSER_NO_SET';

const credentialsMock = {
    get: jest.fn<Promise<unknown[]>, [unknown]>(),
};
const context = { credentials: credentialsMock } as unknown as BrowserContext;

const request = (id: string, rpId: string) => Request_CredentialIdAndRpId.fromPartial({ id, rpId });

describe('getCredential', () => {
    beforeEach(() => {
        jest.clearAllMocks();
    });

    it('returns the first matching credential', async () => {
        credentialsMock.get.mockResolvedValue([
            { id: 'abc', rpId: 'localhost', userHandle: 'u', privateKey: 'priv', publicKey: 'pub' },
            { id: 'other', rpId: 'localhost', userHandle: 'u2', privateKey: 'p2', publicKey: 'k2' },
        ]);

        const response = await getCredential(request('abc', NO_SET), context);

        expect(credentialsMock.get).toHaveBeenCalledWith({ id: 'abc' });
        expect(response.id).toBe('abc');
        expect(response.rpId).toBe('localhost');
    });

    it.each([
        ['id', request('does-not-exist', NO_SET), 'No credential found with id "does-not-exist".'],
        ['rpId', request(NO_SET, 'example.com'), 'No credential found with rpId "example.com".'],
        [
            'id and rpId',
            request('does-not-exist', 'example.com'),
            'No credential found with id "does-not-exist" and rpId "example.com".',
        ],
    ])('fails with a clear error when no credential matches the %s', async (_case, req, message) => {
        credentialsMock.get.mockResolvedValue([]);

        await expect(getCredential(req, context)).rejects.toThrow(new Error(message));
    });
});
