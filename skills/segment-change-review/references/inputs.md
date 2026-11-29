# Review inputs

An intent is JSON. Set `schema_version` to `1`. The checked environment IDs must cover the project; aliases are what the report displays. Use synthetic identity aliases and scalar traits.

~~~json
{
  "schema_version": 1,
  "api_origin": "http://127.0.0.1:38080",
  "project_id": 42,
  "environments": [
    { "id": 101, "alias": "lab-staging" },
    { "id": 102, "alias": "lab-protected" }
  ],
  "primary": { "segment_id": 201, "rule_file": "shared-rule.json" },
  "alternative": { "segment_id": 202, "rule_file": "invoice-only-rule.json" },
  "profiles": [
    { "id": "trial-ca", "traits": { "plan": "trial" } }
  ],
  "allowed_changes": [
    { "environment": "lab-staging", "flag": "invoice_preview", "profile": "trial-ca", "before": false, "after": true }
  ],
  "required_changes": [
    { "environment": "lab-staging", "flag": "invoice_preview", "profile": "trial-ca", "before": false, "after": true }
  ]
}
~~~

Rule files stay alongside the intent or in one of its subdirectories. Each contains a complete, nonempty `ALL` group of string `EQUAL` or `IN` trait conditions.

~~~json
{
  "type": "ALL",
  "conditions": [{ "property": "plan", "operator": "IN", "value": ["paid", "trial"] }],
  "rules": []
}
~~~

The optional alternative points to an existing feature-specific segment. Its direct overrides must fit the intended environment and flag. Live mode uses a scoped, preconfigured Flagsmith management credential and verifies the source again before publishing a decision. Fixture mode uses a supplied local capture and labels the report accordingly. The comparison covers Boolean flag outcomes on the supplied profiles. [Flagsmith CLI guide](https://docs.flagsmith.com/integrating-with-flagsmith/CLI)

## Generate synthetic profiles for an audience

Add `trait_domains` to the intent. Declare unique string values for each direct trait. Include `null` when the domain should cover a missing trait. The reviewer tests every declared combination up to a total of 64 profiles. `profiles` is optional in this mode. Any supplied profile must fit the declared domain. Omit a missing key from the profile's `traits` object.

~~~json
{
  "trait_domains": {"plan": ["paid", "trial", "free", null], "region": ["CA", "US"]},
  "profiles": [{"id": "trial-us", "traits": {"plan": "trial", "region": "US"}}],
  "allowed_changes": [
    {"environment": "lab-staging", "flag": "invoice_preview", "traits": {"plan": "trial"}, "before": false, "after": true}
  ],
  "required_changes": [
    {"environment": "lab-staging", "flag": "invoice_preview", "traits": {"plan": "trial"}, "before": false, "after": true}
  ]
}
~~~

A change row selects either one supplied `profile` alias or a set of profiles via a `traits` object. Use `traits` selectors for generated cases. All traits in that object must match. A required row demands the exact before and after values for every matching profile. An empty match means the intent is incomplete.

For each proposal, the reviewer checks the proposed rule and competing segment rules on its direct consumers. Generation covers one `ALL` group of direct string `EQUAL` or `IN` conditions per relevant segment. A rule with undeclared traits, an unsupported relevant rule, or an identity-specific override of an affected flag makes that proposal inconclusive. Both proposals use the same generated cases. [Flagsmith segment precedence](https://docs.flagsmith.com/flagsmith-concepts/segments)

Use synthetic labels and values for any data in the intent. The report includes the generated and supplied counts and one unexpected-change witness with its synthetic traits. To save that case as a named regression profile, copy `witness_case.profile` from `review.json` into the same intent's `profiles` and rerun the review.
