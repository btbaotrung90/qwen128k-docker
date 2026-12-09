param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[a-z0-9][a-z0-9_-]{2,}$')]
    [string]$DockerHubUser
)
$ErrorActionPreference = 'Stop'
$qwenDocker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $qwenDocker) {
    throw 'Can cai va mo Docker Desktop (Linux containers) truoc. Khong chay file nay trong Bitvise.'
}
$qwenDockerOs = & docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0 -or $qwenDockerOs -ne 'linux') {
    throw 'Docker chua san sang o che do Linux containers.'
}
$qwenImage = "$DockerHubUser/qwen128k:llama-b13101-iq3xxs"
Write-Host 'Dang nhap Docker Hub trong terminal nay. Khong gui mat khau/token vao chat.'
& docker login --username $DockerHubUser
if ($LASTEXITCODE -ne 0) { throw 'Dang nhap Docker Hub that bai.' }
Push-Location -LiteralPath $PSScriptRoot
try {
    & docker build --platform linux/amd64 --progress plain --tag $qwenImage .
    if ($LASTEXITCODE -ne 0) { throw 'Dong goi Docker that bai; chua push.' }
    & docker run --rm --entrypoint python3 $qwenImage /opt/qwen/runtime.py --verify-image
    if ($LASTEXITCODE -ne 0) { throw 'Image chua co du model; chua push.' }
    & docker run --rm --entrypoint /opt/qwen/probe_tokenizer.sh $qwenImage
    if ($LASTEXITCODE -ne 0) { throw 'Tokenizer qwen4 khong tuong thich; chua push.' }
    & docker run --rm --entrypoint python3 $qwenImage /opt/qwen/tests/probe_server_args.py
    if ($LASTEXITCODE -ne 0) { throw 'Tham so khoi dong khong hop le; chua push.' }
    & docker push $qwenImage
    if ($LASTEXITCODE -ne 0) { throw 'Push chua thanh cong; chua dung image nay tren Vast.' }
    Write-Host "Da push. Image Path:Tag tren Vast: $qwenImage"
    Write-Host 'Chon Interactive shell server, SSH; mo cong 8888; disk 64 GB; dan vast-onstart.txt.'
    Write-Host 'Chua kiem thu inference 128K tren GPU.'
} finally {
    Pop-Location
}
