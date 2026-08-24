param(
    [switch]$SourceOnly,
    [switch]$Json
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")
Set-Location -LiteralPath $repoRoot

$failures = New-Object System.Collections.Generic.List[object]
$warnings = New-Object System.Collections.Generic.List[object]

function Add-Finding {
    param(
        [string]$Severity,
        [string]$Code,
        [string]$Path,
        [int]$Line = 0,
        [string]$Message
    )

    $finding = [ordered]@{
        severity = $Severity
        code = $Code
        path = $Path
        line = $Line
        message = $Message
    }
    if ($Severity -eq "fail") {
        $failures.Add($finding) | Out-Null
    } else {
        $warnings.Add($finding) | Out-Null
    }
}

function Get-RelativePath {
    param([string]$Path)

    $full = [System.IO.Path]::GetFullPath($Path)
    $root = [System.IO.Path]::GetFullPath($repoRoot.Path)
    if ($full.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $full.Substring($root.Length).TrimStart("\", "/")
    }
    return $full
}

$sourceRoots = @(
    "README.md",
    ".env.example",
    ".gitignore",
    "requirements.txt",
    "geo_mvp",
    "examples",
    "docs",
    "n8n",
    "ops"
)

$sourceFiles = New-Object System.Collections.Generic.List[System.IO.FileInfo]
foreach ($root in $sourceRoots) {
    $sourcePath = Join-Path $repoRoot.Path $root
    if (Test-Path -LiteralPath $sourcePath -PathType Leaf) {
        $sourceFiles.Add((Get-Item -LiteralPath $sourcePath)) | Out-Null
    } elseif (Test-Path -LiteralPath $sourcePath -PathType Container) {
        Get-ChildItem -LiteralPath $sourcePath -Recurse -File -Force -ErrorAction SilentlyContinue |
            Where-Object {
                $_.FullName -notmatch "\\__pycache__\\|\\node_modules\\|\\storage\\logs\\|\\output\\" -and
                $_.Length -lt 8MB
            } |
            ForEach-Object { $sourceFiles.Add($_) | Out-Null }
    }
}

$presetSourceMarker = ("pasted-" + "text.txt")
$forbiddenTerms = @(
    $presetSourceMarker
)

$privateTermsPath = Join-Path $PSScriptRoot "release_audit.private_terms.local.txt"
if (Test-Path -LiteralPath $privateTermsPath) {
    Get-Content -LiteralPath $privateTermsPath -Encoding UTF8 |
        Where-Object { -not [string]::IsNullOrWhiteSpace($_) -and -not $_.TrimStart().StartsWith("#") } |
        ForEach-Object { $forbiddenTerms += $_.Trim() }
}

$forbiddenRegex = [ordered]@{
    "openai_style_key" = "sk-[A-Za-z0-9_\-]{20,}"
    "nvidia_style_key" = "nvapi_[A-Za-z0-9_\-]{20,}"
    "feishu_app_id_value" = "cli_[A-Za-z0-9]{12,}"
    "feishu_base_token_value" = "bascn_[A-Za-z0-9]{12,}"
    "bearer_token_literal" = "Bearer\s+[A-Za-z0-9_\-\.]{16,}"
    "mainland_mobile_literal" = "(?<!\d)1[3-9][0-9]{9}(?!\d)"
    "external_api_key_fragment" = "AQ\.[A-Za-z0-9_\-]{12,}"
}

foreach ($file in $sourceFiles) {
    $relative = Get-RelativePath $file.FullName
    try {
        $text = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8
    } catch {
        Add-Finding -Severity "warn" -Code "unreadable_source_file" -Path $relative -Message $_.Exception.Message
        continue
    }

    foreach ($term in $forbiddenTerms) {
        if ($text.Contains($term)) {
            $lineNumber = 1
            foreach ($line in ($text -split "`r?`n")) {
                if ($line.Contains($term)) {
                    Add-Finding -Severity "fail" -Code "forbidden_term" -Path $relative -Line $lineNumber -Message "包含禁止公开的样例或内部来源词：$term"
                }
                $lineNumber += 1
            }
        }
    }

    foreach ($key in $forbiddenRegex.Keys) {
        $matches = [regex]::Matches($text, $forbiddenRegex[$key])
        foreach ($match in $matches) {
            $before = $text.Substring(0, $match.Index)
            $lineNumber = (($before -split "`r?`n").Count)
            Add-Finding -Severity "fail" -Code $key -Path $relative -Line $lineNumber -Message "疑似真实密钥或 token 值"
        }
    }
}

if (-not $SourceOnly) {
    if (Test-Path -LiteralPath ".env") {
        Add-Finding -Severity "fail" -Code "private_env_present" -Path ".env" -Message "根目录存在真实环境变量文件，不能进入公开仓库"
    }

    $artifactRules = @(
        @{ Filter = "*.zip"; Code = "archive_artifact"; Message = "工作区存在 zip 历史包或导出包" },
        @{ Filter = "*.sqlite"; Code = "sqlite_artifact"; Message = "工作区存在 SQLite 运行数据库" },
        @{ Filter = "*.db"; Code = "db_artifact"; Message = "工作区存在数据库文件" },
        @{ Filter = "GEO_全部公司资料_*.json"; Code = "customer_export"; Message = "工作区存在真实公司资料导出" }
    )
    foreach ($rule in $artifactRules) {
        Get-ChildItem -LiteralPath . -Recurse -File -Force -Filter $rule.Filter -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch "\\node_modules\\|\\output\\smoke\\" } |
            ForEach-Object {
                Add-Finding -Severity "fail" -Code $rule.Code -Path (Get-RelativePath $_.FullName) -Message $rule.Message
            }
    }

    Get-ChildItem -LiteralPath . -Recurse -File -Force -Filter "*.log" -ErrorAction SilentlyContinue |
        Where-Object { $_.Length -gt 10MB -and $_.FullName -notmatch "\\node_modules\\" } |
        ForEach-Object {
            $sizeMb = [math]::Round($_.Length / 1MB, 2)
            Add-Finding -Severity "fail" -Code "large_log_artifact" -Path (Get-RelativePath $_.FullName) -Message "大日志文件 ${sizeMb}MB，不能进入公开仓库"
        }
}

$result = [ordered]@{
    ok = ($failures.Count -eq 0)
    mode = $(if ($SourceOnly) { "source_only" } else { "workspace" })
    failure_count = $failures.Count
    warning_count = $warnings.Count
    failures = $failures
    warnings = $warnings
}

if ($Json) {
    $result | ConvertTo-Json -Depth 8
} else {
    if ($result.ok) {
        Write-Host "Release audit passed ($($result.mode))."
    } else {
        Write-Host "Release audit failed ($($result.mode)): $($failures.Count) failure(s)."
        $failures | Select-Object -First 80 | ForEach-Object {
            $location = $_.path
            if ($_.line -gt 0) { $location = "${location}:$($_.line)" }
            Write-Host "[$($_.code)] $location - $($_.message)"
        }
    }
    if ($warnings.Count -gt 0) {
        Write-Host "Warnings: $($warnings.Count)"
    }
}

if ($failures.Count -gt 0) {
    exit 1
}

