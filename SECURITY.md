# Security policy

## Supported versions

ViewPrism is pre-release software. Only the [latest release](https://github.com/marc2825/ViewPrism/releases)
receives fixes; please update to it first.

## Reporting a vulnerability

Please do not report security problems in public issues or pull requests. Report them privately
through GitHub: **Security** tab → **Report a vulnerability**
([open a private report](https://github.com/marc2825/ViewPrism/security/advisories/new)). Include the
ViewPrism, Blender and OS versions and the steps to reproduce.

You can expect a first answer within about a week. Please give us reasonable time to fix the issue
before you disclose it.

## Scope

ViewPrism is a local Blender add-on. It makes no network connections, runs no external programs and
writes only into the output folder you choose (manifest permission: `files`). In scope: writing
outside that folder, path handling, crashes caused by crafted scenes, and anything that changes a
user's scene or files unexpectedly. Report vulnerabilities in Blender itself to the Blender project.

## 日本語

脆弱性は公開の Issue やプルリクエストに書かず、GitHub の **Security** タブ → **Report a vulnerability**
（[非公開で報告する](https://github.com/marc2825/ViewPrism/security/advisories/new)）から報告してください。
ViewPrism・Blender・OS のバージョンと再現手順を添えてください。修正は最新のリリースにのみ行います。
