[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('sources', 'projects', 'retrieve', 'knowledge', 'reference', 'asset', 'worksheets', 'run', 'history', 'status', 'result', 'download')]
    [string]$Action,
    [ValidateRange(1, 65535)][int]$Port = 8770,
    [string]$Game,
    [string]$Version,
    [ValidateSet('kpi', 'event', 'payment', 'schema', 'other')][string]$Category = 'other',
    [string]$Keywords,
    [ValidateSet('local', 'thinkingdata', 'odps', 'hologres')][string]$Source,
    [string]$Region,
    [string]$Project,
    [string]$AssetId,
    [string]$SqliteTable,
    [string]$Worksheet,
    [string]$SqlFile,
    [string]$Title,
    [string]$MetadataFile,
    [switch]$IncludeExternalContext,
    [string]$Id,
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'
$baseUri = "http://127.0.0.1:$Port/api"
$encodedId = [Uri]::EscapeDataString($Id)

function Invoke-PlatformRequest {
    param([string]$Path, [hashtable]$Payload, [string]$Destination)

    $request = @{
        Uri = "$baseUri/$Path"
        UseBasicParsing = $true
        TimeoutSec = 30
        MaximumRedirection = 0
    }
    if ($null -ne $Payload) {
        $request.Method = 'Post'
        $request.ContentType = 'application/json; charset=utf-8'
        $request.Body = [Text.Encoding]::UTF8.GetBytes(($Payload | ConvertTo-Json -Depth 10 -Compress))
    }
    if ($Destination) {
        $request.OutFile = $Destination
    }
    Invoke-RestMethod @request
}

if ($Action -in @('reference', 'asset', 'worksheets', 'status', 'result', 'download') -and
    ($Id -notmatch '^[a-zA-Z0-9_-]+$')) {
    throw "Supply a valid platform ID with -Id for '$Action'."
}

$response = switch ($Action) {
    'sources' { Invoke-PlatformRequest 'query-sources' }
    'projects' { Invoke-PlatformRequest 'knowledge/projects' }
    'retrieve' {
        if (-not $Game -or -not $Version) { throw 'Supply -Game and -Version.' }
        Invoke-PlatformRequest 'ai/retrieve' @{
            game = $Game; version = $Version; category = $Category; keywords = $Keywords
            source = $Source; region = $Region; project = $Project
        }
    }
    'knowledge' {
        $query = [Uri]::EscapeDataString($Keywords)
        $gameFilter = [Uri]::EscapeDataString($Game)
        Invoke-PlatformRequest "knowledge?q=$query&game=$gameFilter"
    }
    'reference' { Invoke-PlatformRequest "knowledge/$encodedId" }
    'asset' { Invoke-PlatformRequest "assets/$encodedId" }
    'worksheets' { Invoke-PlatformRequest "assets/$encodedId/worksheets" }
    'run' {
        if (-not $Source -or -not $SqlFile -or [string]::IsNullOrWhiteSpace($Title)) {
            throw 'Supply -Source, -SqlFile and -Title.'
        }
        if ($Source -eq 'local') {
            if (-not $AssetId) { throw 'Supply -AssetId for a local backup.' }
            $Region = 'local'
            $Project = 'backup'
        } elseif (-not $Region -or -not $Project -or -not $Game -or -not $Version) {
            throw 'Supply -Region, -Project, -Game and -Version for a cloud query.'
        }
        $sql = Get-Content -LiteralPath $SqlFile -Encoding UTF8 -Raw
        if ([string]::IsNullOrWhiteSpace($sql)) { throw 'The SQL file is empty.' }
        $payload = @{
            source = $Source; region = $Region; project = $Project
            game = $Game; version = $Version; category = $Category
            asset_id = $AssetId; sqlite_table = $SqliteTable; worksheet = $Worksheet
            title = "[Codex] $Title"; sql = $sql
        }
        if ($MetadataFile) {
            $metadata = Get-Content -LiteralPath $MetadataFile -Encoding UTF8 -Raw
            if ($metadata -notmatch '^\s*\{') { throw 'The metadata file must contain a JSON object.' }
            $payload.external_context = $metadata | ConvertFrom-Json
        }
        Invoke-PlatformRequest 'runs' $payload
    }
    'history' { Invoke-PlatformRequest 'runs' }
    'status' {
        $path = "runs/$encodedId"
        if ($IncludeExternalContext) { $path += '?include=external_context' }
        Invoke-PlatformRequest $path
    }
    'result' { Invoke-PlatformRequest "runs/$encodedId/result" }
    'download' {
        if (-not $OutputFile) { throw 'Supply -OutputFile for the CSV.' }
        $destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputFile)
        if (Test-Path -LiteralPath $destination) { throw 'Choose a new CSV output path.' }
        Invoke-PlatformRequest "runs/$encodedId/download" -Destination $destination
        @{ id = $Id; path = $destination }
    }
}

ConvertTo-Json -InputObject $response -Depth 40
