# Install the local-only preview bridge. Never install on the hosted CMS.
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot '..\local-wordpress\uchiwa-local-preview.php'
$root = 'D:\Local Wp Sites\shin-pf\app\public'
$php = Join-Path $env:APPDATA 'Local\lightning-services\php-8.4.28+4\bin\win64\php.exe'
$ini = Join-Path $env:APPDATA 'Local\run\sJknOlQ4N\conf\php\php.ini'
$wp = 'D:\Local\resources\extraResources\bin\wp-cli\wp-cli.phar'
if (!(Test-Path -LiteralPath (Join-Path $root 'wp-config.php'))) { throw 'Local site not found' }
$site = & $php -c $ini -d display_errors=0 $wp --path=$root --skip-plugins --skip-themes option get siteurl 2>$null
if ($LASTEXITCODE -ne 0 -or $site -ne 'http://shin-pf.local') { throw 'Unexpected WordPress site URL' }
$environment = & $php -c $ini -d display_errors=0 $wp --path=$root --skip-plugins --skip-themes eval 'echo wp_get_environment_type();' 2>$null
if ($LASTEXITCODE -ne 0 -or $environment -ne 'local') { throw 'Not a Local WordPress environment' }
& $php -n -l $source
if ($LASTEXITCODE -ne 0) { throw 'PHP syntax check failed' }
$dir = Join-Path $root 'wp-content\mu-plugins'
$dest = Join-Path $dir 'uchiwa-local-preview.php'
if (Test-Path -LiteralPath $dest) {
    if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $dest).Hash) { throw 'Different installed plugin; review before replacing' }
    Write-Output 'Local preview bridge already installed and identical'
    exit 0
}
if (!(Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
Copy-Item -LiteralPath $source -Destination $dest
if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $dest).Hash) { throw 'Plugin copy mismatch' }
Write-Output 'Local preview bridge installed; SHA-256 matches'
