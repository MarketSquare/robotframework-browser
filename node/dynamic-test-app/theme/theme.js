// Companion of the Test App themes. Marks pages shown in a frame, which get no header bar,
// and dresses same-origin frames the server does not serve, such as srcdoc iframes.
(() => {
    const stylesheet = document.currentScript && document.currentScript.dataset.stylesheet;
    if (window.top !== window.self) {
        document.documentElement.dataset.framed = '';
    }
    if (!stylesheet) {
        return;
    }

    function dress(frame) {
        let doc;
        try {
            doc = frame.contentDocument;
        } catch {
            return;
        }
        if (!doc || !doc.head || doc.querySelector('[data-test-app-theme]')) {
            return;
        }
        doc.documentElement.dataset.framed = '';
        const link = doc.createElement('link');
        link.rel = 'stylesheet';
        link.href = stylesheet;
        link.dataset.testAppTheme = '';
        doc.head.appendChild(link);
    }

    function watch(frame) {
        frame.addEventListener('load', () => dress(frame));
        dress(frame);
    }

    function start() {
        document.querySelectorAll('iframe').forEach(watch);
        new MutationObserver((records) => {
            for (const record of records) {
                record.addedNodes.forEach((node) => {
                    if (node.tagName === 'IFRAME') {
                        watch(node);
                    }
                });
            }
        }).observe(document.documentElement, { childList: true, subtree: true });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start);
    } else {
        start();
    }
})();
