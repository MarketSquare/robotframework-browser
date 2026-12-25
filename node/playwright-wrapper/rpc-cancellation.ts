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

export class RpcCancelledError extends Error {
    constructor() {
        super('RPC cancelled');
        this.name = 'RpcCancelledError';
    }
}

export function awaitWithSignal<T>(promise: Promise<T>, signal?: AbortSignal): Promise<T> {
    if (!signal) return promise;
    if (signal.aborted) {
        promise.catch(() => {});
        return Promise.reject(new RpcCancelledError());
    }
    return new Promise<T>((resolve, reject) => {
        const onAbort = () => {
            promise.catch(() => {});
            reject(new RpcCancelledError());
        };
        signal.addEventListener('abort', onAbort, { once: true });
        promise.then(
            (value) => {
                signal.removeEventListener('abort', onAbort);
                if (signal.aborted) {
                    reject(new RpcCancelledError());
                    return;
                }
                resolve(value);
            },
            (error: unknown) => {
                signal.removeEventListener('abort', onAbort);
                reject(error instanceof Error ? error : new Error(String(error)));
            },
        );
    });
}
