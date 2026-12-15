const config = {
  extends: ["stylelint-config-standard"],
  rules: {
    "at-rule-no-unknown": [true, { ignoreAtRules: ["theme"] }],
    "at-rule-empty-line-before": null,
    "color-hex-length": null,
    "declaration-empty-line-before": null,
    "hue-degree-notation": null,
    "import-notation": null,
    "lightness-notation": null,
    "media-feature-range-notation": null,
    "no-descending-specificity": null,
    "no-duplicate-selectors": null,
    "property-no-vendor-prefix": null,
    "rule-empty-line-before": null,
    "value-keyword-case": null,
  },
};

export default config;
