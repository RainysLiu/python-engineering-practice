import js from "@eslint/js";
import globals from "globals";
import unused from "eslint-plugin-unused-imports";

export default [
    {
        files: ["app/static/**/*.js"],
        languageOptions: { globals: globals.browser, sourceType: "module" },
        plugins: { "unused-imports": unused },
        rules: {
            ...js.configs.recommended.rules,
            "no-unused-vars": "off",
            "unused-imports/no-unused-imports": "error",
            "unused-imports/no-unused-vars": [
                "error",
                {
                    args: "all",
                    argsIgnorePattern: "^_",
                    caughtErrors: "all",
                    caughtErrorsIgnorePattern: "^_",
                },
            ],
            "no-console": ["error", { allow: ["warn", "error"] }],
            "no-debugger": "error",
            "no-duplicate-imports": "error",
            "prefer-const": "error",
            eqeqeq: ["error", "always"],
        },
    },
];
