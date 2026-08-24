param(
    [string]$SessionName = "feishu-work",
    [string]$BaseUrl = "",
    [string]$StatePath = ""
)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$PSDefaultParameterValues['Out-File:Encoding'] = 'utf8'

if ([string]::IsNullOrWhiteSpace($BaseUrl)) {
    throw "请通过 -BaseUrl 传入你自己的飞书 Base 地址。"
}
if ([string]::IsNullOrWhiteSpace($StatePath)) {
    $StatePath = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")).Path ".playwright\auth\feishu-state.json"
}

$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $env:USERPROFILE ".cache\ms-playwright"

if (-not (Test-Path -LiteralPath $StatePath)) {
    throw "未找到登录态文件: $StatePath"
}

$openArgs = @(
    "--yes",
    "--package", "@playwright/cli",
    "playwright-cli",
    "-s=$SessionName",
    "open",
    "about:blank",
    "--headed"
)

$loadArgs = @(
    "--yes",
    "--package", "@playwright/cli",
    "playwright-cli",
    "-s=$SessionName",
    "state-load",
    $StatePath
)

$gotoArgs = @(
    "--yes",
    "--package", "@playwright/cli",
    "playwright-cli",
    "-s=$SessionName",
    "goto",
    $BaseUrl
)

& npx @openArgs
& npx @loadArgs
& npx @gotoArgs
