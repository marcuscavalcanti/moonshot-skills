# Contributing

Start with a decision that a user could get wrong. Include a small synthetic fixture, the expected result, a counterexample and a test. Describe the unit, denominator, selection rule, observation window and missing values. Never attach real logs or customer information.

## Local checks

Use Python 3.10 or newer and Node.js 20 or newer.

```sh
python3 -m unittest discover -s tests -v
node --test skills/agent-flow-metrics/assets/kit-design/conferir.test.mjs
```

If available, run `claude plugin validate . --strict`. Keep the skill portable with no runtime packages. For a new input adapter, reject unknown layouts and demonstrate that malformed data cannot turn into a positive result. For copy changes, keep the HTML template intact, run the bundled checker and inspect the four layouts and printed pages specified in section 11 of the design guide.

## Release checklist

1. Update both plugin versions, the marketplace entry, the engine version, README links and changelog. Explain changes to data contracts and preserve prior evidence.
2. Review the staged paths for private data and validate the design kit against its approved source. Review CI on a clean commit.
3. Build `python3 tools/package_skill.py` twice from the release commit. Verify matching checksums. Test the extracted portable skill in isolation.
4. Tag the reviewed commit using `vMAJOR.MINOR.PATCH`. Publish the ZIP and `SHA256SUMS`. Read the release back and confirm hashes.

Use a fresh major version for incompatible stable contracts. Before 1.0, document incompatible changes in a minor version. Corrections without contract changes use a patch version.
