import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
    rules: {
      'no-restricted-globals': ['error',
        { name: 'localStorage', message: 'Never store tokens in browser storage.' },
        { name: 'sessionStorage', message: 'Never store tokens in browser storage.' },
      ],
      'no-restricted-properties': ['error',
        { object: 'window', property: 'localStorage', message: 'Never store tokens in browser storage.' },
        { object: 'window', property: 'sessionStorage', message: 'Never store tokens in browser storage.' },
      ],
      'no-restricted-syntax': ['error',
        { selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']", message: 'XSS risk: never render raw HTML.' },
        { selector: "MemberExpression[property.name='innerHTML']", message: 'XSS risk: never assign innerHTML.' },
        { selector: "CallExpression[callee.name='eval']", message: 'eval is forbidden.' },
      ],
    },
  },
])
