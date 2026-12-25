import eslint from '@eslint/js';
import globals from 'globals';
import simpleImportSort from 'eslint-plugin-simple-import-sort';
import tseslint from 'typescript-eslint';

const WALL_CLOCK_MESSAGE =
    'Deadlines and elapsed times use performance.now(), which the wall clock cannot jump. ' +
    'Timestamps for logs and file names use new Date().';

export default tseslint.config(
    // The recorder toolbar in playwright-wrapper/static is ours and linted;
    // css-selector.js and recorder-rewrite-action.js there are built from page/*.ts.
    {
        ignores: [
            '**/generated/**',
            '**/dist/**',
            '**/dynamic-test-app/static/**',
            '**/playwright-wrapper/static/css-selector.js',
            '**/playwright-wrapper/static/recorder-rewrite-action.js',
        ],
    },
    eslint.configs.recommended,
    tseslint.configs.recommendedTypeChecked,
    {
        plugins: { 'simple-import-sort': simpleImportSort },
        languageOptions: {
            parserOptions: {
                project: true,
                tsconfigRootDir: import.meta.dirname,
            },
        },
        rules: {
            'simple-import-sort/imports': 'error',
            'simple-import-sort/exports': 'error',
            // `any` flows pervasively from proto-generated types; these rules
            // would require wholesale re-typing of the gRPC layer to satisfy.
            '@typescript-eslint/no-explicit-any': 'off',
            '@typescript-eslint/no-unsafe-assignment': 'off',
            '@typescript-eslint/no-unsafe-argument': 'off',
            '@typescript-eslint/no-unsafe-return': 'off',
            '@typescript-eslint/no-unsafe-call': 'off',
            '@typescript-eslint/no-unsafe-member-access': 'off',
            // Async-without-await is a valid pattern for interface consistency.
            '@typescript-eslint/require-await': 'off',
            '@typescript-eslint/ban-ts-comment': [
                'error',
                {
                    'ts-expect-error': false,
                    'ts-ignore': false,
                    'ts-nocheck': false,
                    'ts-check': false,
                    minimumDescriptionLength: 5,
                },
            ],
        },
    },
    {
        files: ['**/playwright-wrapper/**/*.ts'],
        ignores: ['**/playwright-wrapper/__tests__/**'],
        rules: {
            'no-restricted-properties': [
                'error',
                {
                    object: 'Date',
                    property: 'now',
                    message: WALL_CLOCK_MESSAGE,
                },
            ],
            'no-restricted-syntax': [
                'error',
                {
                    selector:
                        "CallExpression[callee.property.name=/^(getTime|valueOf)$/][callee.object.type='NewExpression'][callee.object.callee.name='Date'][callee.object.arguments.length=0]",
                    message: WALL_CLOCK_MESSAGE,
                },
            ],
        },
    },
    {
        // Plain JS build scripts: disable type-aware rules and add Node globals.
        files: ['**/*.js'],
        extends: [tseslint.configs.disableTypeChecked],
        languageOptions: {
            globals: globals.node,
        },
        rules: {
            // CJS build scripts use require() — this is intentional.
            '@typescript-eslint/no-require-imports': 'off',
        },
    },
    {
        // Runs in the page under test, not in Node.
        files: ['**/playwright-wrapper/static/recorder-toolbar.js'],
        languageOptions: {
            sourceType: 'script',
            globals: globals.browser,
        },
    },
);