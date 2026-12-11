import * as express from 'express';
import * as fs from 'fs';
import * as path from 'path';

const MARKER = 'data-test-app-theme';

export function themeTags(name: string): string {
    return (
        `<link rel="stylesheet" href="/theme/${name}.css" ${MARKER}>` +
        `<script src="/theme/theme.js" data-stylesheet="/theme/${name}.css" ${MARKER}></script>`
    );
}

export function injectTheme(html: string, tags: string): string {
    if (html.includes(MARKER)) {
        return html;
    }
    const headEnd = html.search(/<\/head>/i);
    if (headEnd !== -1) {
        return html.slice(0, headEnd) + tags + html.slice(headEnd);
    }
    // Without </head> the tags still have to end up in the head, before anything the page or a
    // test adds there later, so that those win over the theme.
    const bodyStart = html.search(/<body[\s>]/i);
    if (bodyStart !== -1) {
        return html.slice(0, bodyStart) + tags + html.slice(bodyStart);
    }
    const htmlStart = html.match(/<html[^>]*>/i);
    if (htmlStart?.index !== undefined) {
        const end = htmlStart.index + htmlStart[0].length;
        return html.slice(0, end) + tags + html.slice(end);
    }
    return tags + html;
}

function isHtml(body: unknown, contentType: string | undefined): body is string {
    if (typeof body !== 'string' || !body.trimStart().startsWith('<')) {
        return false;
    }
    return contentType === undefined || contentType.startsWith('text/html');
}

export function resolveHtmlFile(requestPath: string, roots: string[]): string | undefined {
    let relative: string;
    try {
        relative = decodeURIComponent(requestPath);
    } catch {
        return undefined;
    }
    if (relative.endsWith('/')) {
        relative += 'index.html';
    }
    if (path.extname(relative) !== '.html') {
        return undefined;
    }
    for (const root of roots) {
        const file = path.join(root, relative);
        if (file.startsWith(root + path.sep) && fs.existsSync(file) && fs.statSync(file).isFile()) {
            return file;
        }
    }
    return undefined;
}

/**
 * Dresses every HTML page the Test App serves in the theme ``name``: the static pages under
 * ``roots`` and the pages that routes build in code. Without a theme the server never calls
 * this, so the acceptance tests always see the plain pages.
 */
export function registerTheme(app: express.Express, name: string, roots: string[], themeDir: string): void {
    if (!fs.existsSync(path.join(themeDir, `${name}.css`))) {
        throw new Error(`Unknown theme '${name}': ${path.join(themeDir, `${name}.css`)} does not exist`);
    }
    const tags = themeTags(name);
    app.use('/theme', express.static(themeDir));
    app.use((req, res, next) => {
        const send = res.send.bind(res);
        res.send = (body?: unknown) => send(isHtml(body, res.get('Content-Type')) ? injectTheme(body, tags) : body);
        if (req.method !== 'GET' && req.method !== 'HEAD') {
            next();
            return;
        }
        const file = resolveHtmlFile(req.path, roots);
        if (!file) {
            next();
            return;
        }
        res.type('html').send(fs.readFileSync(file, 'utf8'));
    });
}
