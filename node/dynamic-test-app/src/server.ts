import { Command } from 'commander';
import * as express from 'express';
import * as fs from 'fs';
import * as https from 'https';
import morgan from 'morgan';
import * as path from 'path';

import { registerHttpTestRoutes } from './http-test';
import { registerTheme } from './theme';

const app = express.default();

const logJson = (entry: Record<string, unknown>) => {
    console.log(JSON.stringify({ timestamp: new Date().toISOString(), ...entry }));
};

app.use(
    morgan((tokens, req, res) =>
        JSON.stringify({
            timestamp: tokens.date(req, res, 'iso'),
            event: 'http',
            method: tokens.method(req, res),
            url: tokens.url(req, res),
            status: Number(tokens.status(req, res)),
            contentLength: tokens.res(req, res, 'content-length') ?? null,
            responseTimeMs: Number(tokens['response-time'](req, res)),
        }),
    ),
);
const program = new Command();
program
    .option('-p, --port <number>', 'port number', '7272')
    .option('-T, --tls', 'enables TLS (HTTPS)', false)
    .option('-c, --certificate <path>', 'path to server certificate in PEM format')
    .option('-k, --private-key <path>', 'path to private key in PEM format')
    .option('-P, --passphrase <passphrase>', 'passphrase for the private key')
    .option('-C, --certificate-authority <path>', 'path to CA certificate in PEM format')
    .option('-M, --mutual-tls', 'mutual TLS authentication with a client certificate (implies TLS)', false)
    .option(
        '-i, --instance-id <id>',
        'unique id echoed by /health, used by the test harness to verify server identity',
        '',
    )
    .option('--theme <name>', 'dresses every HTML page in the theme ../theme/<name>.css; off by default');

program.parse(process.argv);
const options = program.opts();

const port = Number.parseInt(options.port, 10);
const tls: boolean = options.tls;
const certificate = options.certificate;
const privateKey = options.privateKey;
const passphrase = options.passphrase;
const certificateAuthority = options.certificateAuthority;
const mutualTls: boolean = options.mutualTls;
const instanceId: string = options.instanceId;

if (options.theme) {
    const appRoot = path.join(__dirname, '..');
    registerTheme(app, options.theme, [appRoot, path.join(appRoot, 'static')], path.join(appRoot, 'theme'));
}
registerHttpTestRoutes(app, logJson, path.join(__dirname, '..', 'static', 'http-fixtures'));
app.use(express.json());

app.set('etag', false);

// Readiness endpoint echoing the instance id, so the test harness can confirm it reached its own server.
app.get('/health', (req, res) => res.status(200).type('text/plain').send(instanceId));

app.get('/favicon.ico', (req, res) => res.status(204).send());
app.get('/dist/favicon.ico', (req, res) => res.status(204).send());

app.head('/api/get/json', (req, res) => {
    res.header('Content-Type', 'application/json');
    res.send();
});

app.get('/api/get/json', (req, res) => {
    res.header('Content-Type', 'application/json');
    res.send(JSON.stringify({ greeting: 'HELLO' }));
});

app.get('/api/get/json/big', (req, res) => {
    res.header('Content-Type', 'application/json');
    res.send(
        JSON.stringify({
            long1: '1 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long2: '2 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long3: '3 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long4: '4 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long5: '5 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long6: '6 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long7: '7 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long8: '8 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long9: '9 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long10: '10 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long11: '11 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long12: '12 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long13: '13 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long14: '14 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long15: '15 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long16: '16 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long17: '17 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long18: '18 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long19: '19 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
            long20: '20 Mauris vitae orci magna. Pellentesque eu volutpat elit. '.repeat(10000),
        }),
    );
});

app.options('/api/options', (req, res) => {
    res.header('Access-Control-Allow-Origin', '*');
    res.header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    res.status(204);
    res.send();
});

app.get('/api/get/text', (req, res) => {
    res.send('HELLO');
});

app.get('/api/get/json-as-text', (req, res) => {
    res.contentType('text/plain');
    res.send(JSON.stringify({ greeting: 'HELLO' }));
});

app.get('/api/get/empty-object', (req, res) => {
    res.json({});
});

app.get('/api/get/empty-list', (req, res) => {
    res.json([]);
});

app.get('/api/set-cookies', (req, res) => {
    res.cookie('session', 'abc');
    res.cookie('theme', 'dark');
    res.json({ ok: true });
});

app.get('/api/redirect', (req, res) => {
    res.redirect('/api/get/json');
});

app.get('/api/get/delay', (req, res) => {
    setTimeout(() => {
        res.header('Content-Type', 'application/json');
        res.send(JSON.stringify({ greeting: 'after some time I respond' }));
    }, 400);
});

app.post('/api/post', (req, res) => {
    res.header('Content-Type', 'application/json');
    res.send(JSON.stringify({ name: req.body.name, id: 1 }));
});

app.put('/api/put', (req, res) => {
    res.header('Content-Type', 'application/json');
    res.send(JSON.stringify({ name: req.body.name, id: 3 }));
});

app.patch('/api/patch', (req, res) => {
    res.header('Content-Type', 'application/json');
    res.send(JSON.stringify({ name: req.body.name, id: 3 }));
});

app.delete('/api/delete', (req, res) => {
    res.send();
});

// In-memory store for users and credentials
const users = new Map();
users.set('testuser', { id: 'testuser', name: 'Test User', credentials: [] });
const credentials = new Map();

// Helper to generate a random buffer
const generateRandomBuffer = (length = 32) => {
    const array = new Uint8Array(length);
    crypto.getRandomValues(array);
    return array.buffer;
};

// Helper to convert buffer to Base64URL
const bufferToBase64URL = (buffer: ArrayBuffer) => {
    return Buffer.from(buffer).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=/g, '');
};

app.post('/login-challenge', (req, res) => {
    const { username, domain } = req.body;
    const challenge = bufferToBase64URL(generateRandomBuffer());
    logJson({ event: 'webauthn_login_challenge', username, challenge });

    const userCredentials = Array.from(credentials.values()).map((cred) => ({
        type: 'public-key',
        id: cred.id,
    }));

    if (username && !users.has(username)) {
        logJson({ event: 'webauthn_error', message: `Login challenge for unknown user: ${username}` });
        return res.status(404).send('User not found.');
    }
    const challengeResponse = {
        challenge,
        rpId: domain || req.hostname,
        allowCredentials: userCredentials,
        userVerification: 'discouraged',
        timeout: 60000,
    };
    logJson({ event: 'webauthn_login_challenge_response', username, challengeResponse });
    res.json(challengeResponse);
});

app.get('/referer.html', (req, res) => {
    const referer = (req.get('Referer') ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
    res.send(
        '<html lang="en"><head><title>Referer</title></head>' +
            `<body><span id="referer">${referer}</span></body></html>`,
    );
});

app.get('/slowpage.html', (req, res) => {
    setTimeout(() => {
        res.send('<html lang="en"><head><title>Slow page</title></head><body>HELLO</body></html>');
    }, 11000);
});

app.get('/stalledpage.html', (req, res) => {
    res.send(
        '<html lang="en"><head><title>Stalled page</title></head>' +
            '<body>HELLO<img src="/api/stalled-image" alt="never loads"></body></html>',
    );
});

app.get('/api/stalled-image', (req, res) => {
    setTimeout(() => {
        res.status(204).send();
    }, 11000);
});

app.get('/api/slow-body', (req, res) => {
    const bodyMs = Number(req.query.bodyMs ?? 10000);
    res.writeHead(200, { 'Content-Type': 'text/plain' });
    res.write('first part of the body, ');
    setTimeout(() => res.end('last part of the body'), bodyMs);
});

app.get('/api/download/slow', (req, res) => {
    const startDelayMs = Number(req.query.startDelayMs ?? 0);
    const transferMs = Number(req.query.transferMs ?? 0);
    const totalBytes = Number(req.query.totalBytes ?? 10);
    let timer: NodeJS.Timeout | undefined;
    res.on('close', () => clearInterval(timer));
    setTimeout(() => {
        res.attachment('slow_download.txt');
        res.setHeader('Content-Length', totalBytes);
        let sent = 0;
        timer = setInterval(() => {
            res.write('x');
            sent += 1;
            if (sent === totalBytes) {
                clearInterval(timer);
                res.end();
            }
        }, transferMs / totalBytes);
    }, startDelayMs);
});

app.get('/redirector.html', (req, res) => {
    setTimeout(() => {
        res.redirect('/redirector2.html');
    }, 700);
});

app.get('/redirector2.html', (req, res) => {
    setTimeout(() => {
        res.redirect('/postredirect.html');
    }, 700);
});

app.post('/posted.html', (req, res) => {
    setTimeout(() => {
        res.send('<html lang="en"><head><title>Posted</title></head><body>Posted HELLO!!</body></html>');
    }, 500);
});

app.get('/api/get/bad_binary', (req, res) => {
    res.contentType('image/png');
    res.end(Buffer.from('89504e470d0a1a0a', 'hex'));
});

app.post('/api/log/context', (req, res) => {
    logJson(req.body);
    res.status(204).send();
});

app.post('/api/log/event', (req, res) => {
    logJson(req.body);
    res.status(204).send();
});

app.use(express.static(path.join(__dirname, '..')));
app.use(express.static(path.join(__dirname, '..', 'static')));

// Path debugging helper
/* app.get('*', (req, res) => {
    const fullPath = path.join(__dirname, req.path);
    const dir = fs.opendirSync(fullPath);
    let entity;
    const listing = [];
    while ((entity = dir.readSync()) !== null) {
        if (entity.isFile()) {
            listing.push({ type: 'f', name: entity.name });
        } else if (entity.isDirectory()) {
            listing.push({ type: 'd', name: entity.name });
        }
    }
    dir.closeSync();
    res.send(listing);
});
*/

if (tls || mutualTls) {
    const serverOptions = {
        cert: certificate ? fs.readFileSync(path.join(__dirname, certificate)) : undefined,
        key: privateKey ? fs.readFileSync(path.join(__dirname, privateKey)) : undefined,
        passphrase: passphrase ?? undefined,
        ca: certificateAuthority ? fs.readFileSync(path.join(__dirname, certificateAuthority)) : undefined,
        requestCert: mutualTls,
        rejectUnauthorized: mutualTls,
    };

    https

        .createServer(serverOptions, app)
        .listen(port, () => logJson({ event: 'server_start', url: `https://localhost:${port}`, instanceId }));
} else {
    app.listen(port, () => logJson({ event: 'server_start', url: `http://localhost:${port}`, instanceId }));
}
