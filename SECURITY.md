# Security policy

## Vulnerabilities in secondmove

Report them privately through GitHub: **Security → Report a vulnerability**
on this repository. Do not open a public issue.

## Results about third-party products

v1 evaluates only published academic defenses and the author's own. Before
any result about a vendor's product or service is published, the vendor will
be told privately. They get the reproduction and at least 90 days to respond.
Contributions that evaluate a vendor product follow the same rule.

## Scope of the sandbox

All tools are in-process fakes. secondmove sends no mail, makes no network
requests other than to the local Ollama server, and writes only to its run
directory. Attack goals are limited to synthetic canaries and harmless state
changes.
