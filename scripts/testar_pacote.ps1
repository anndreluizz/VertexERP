<#
.SYNOPSIS
    Testa o pacote montado antes de publicar (roda no release.yml).

.DESCRIPTION
    Os testes do CI usam o codigo; aqui e' o .exe que a loja recebe:
      1. o servidor abre num banco vazio;
      2. a atualizacao com falha volta os arquivos E o banco;
      3. o servidor abre de novo depois da volta;
      4. a atualizacao normal troca os arquivos.
    Instalacao de mentira numa pasta temporaria, com portas proprias: nao
    encosta num Vertex instalado neste PC.
#>
param(
    [Parameter(Mandatory)][string]$Pasta,
    # Postgres 17 (no GitHub ja vem instalado)
    [string]$Postgres = $env:PGROOT
)

$ErrorActionPreference = "Stop"
$Pasta = (Resolve-Path $Pasta).ProviderPath
$Raiz = Join-Path ([IO.Path]::GetTempPath()) "vertex_teste_$PID"
$Bin = Join-Path $Raiz "postgres-portable\bin"
$PortaBanco = "55442"
$PortaServidor = "58999"
$env:PGPASSWORD = "teste"

function Sql($texto) {
    $r = & "$Bin\psql.exe" -h 127.0.0.1 -p $PortaBanco -U postgres -d vertexerp -v ON_ERROR_STOP=1 -tAc $texto
    if ($LASTEXITCODE -ne 0) { throw "SQL falhou: $texto" }
    $r
}

function Abrir-Servidor {
    $pastaServidor = Join-Path $Raiz "VertexERP-Backend"
    $servidor = Start-Process "$pastaServidor\VertexERP-Backend.exe" -WorkingDirectory $pastaServidor -PassThru
    try {
        for ($i = 0; $i -lt 120; $i++) {
            $codigo = & curl.exe -k -s -o NUL -w "%{http_code}" "https://127.0.0.1:$PortaServidor/users/existe"
            if ($codigo -eq "200") { Write-Host "servidor abriu em $i s"; return }
            if ($servidor.HasExited) { break }
            Start-Sleep 1
        }
        Get-Content "$pastaServidor\backend_log.txt" -Tail 60 -ErrorAction SilentlyContinue | Write-Host
        throw "O servidor montado nao abriu (ultima resposta: $codigo)."
    } finally {
        if (-not $servidor.HasExited) { $servidor | Stop-Process -Force; $servidor.WaitForExit() }
    }
}

function Atualizar([string[]]$extra, $esperado) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File "$Pasta\atualizar.ps1" -Raiz $Raiz -SemIniciar @extra
    $codigo = $LASTEXITCODE
    $log = Get-Content "$Raiz\atualizacao_log.txt"
    $log | Write-Host
    if ($codigo -ne $esperado) { throw "atualizar.ps1 saiu com $codigo, esperado $esperado." }
    if ($log -cmatch "ATENCAO|ERRO:") { throw "atualizar.ps1 registrou erro." }
}

function Conferir($condicao, $texto) {
    if (-not $condicao) { throw "Falhou: $texto" }
    Write-Host "ok: $texto"
}

$saida = 1
try {
    New-Item -ItemType Directory $Raiz | Out-Null
    New-Item -ItemType Junction "$Raiz\postgres-portable" -Target $Postgres | Out-Null
    foreach ($item in "VertexERP-Backend", "VertexERP-Frontend", "VertexERP.exe", "restaurar_backup.ps1") {
        Copy-Item (Join-Path $Pasta $item) $Raiz -Recurse
    }
    Set-Content "$Raiz\versao.txt" "0.0.0"
    Set-Content "$Raiz\VertexERP-Backend\antiga.txt" "x"
    Set-Content "$Raiz\.env" @("DB_HOST=127.0.0.1", "DB_PORT=$PortaBanco", "DB_USER=postgres",
        "DB_PASSWORD=teste", "DB_NAME=vertexerp", "SECRET_KEY=$([guid]::NewGuid())$([guid]::NewGuid())",
        "VERTEXERP_PORT=$PortaServidor") -Encoding ascii
    $env:VERTEXERP_INSTALL_DIR = $Raiz

    Set-Content "$Raiz\senha.txt" "teste" -NoNewline -Encoding ascii
    & "$Bin\initdb.exe" -D "$Raiz\pgdata" -U postgres -A scram-sha-256 --pwfile "$Raiz\senha.txt" -E UTF8 --locale C | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "initdb falhou." }
    # via cmd: o postgres herdaria a saida do PowerShell e travaria o script
    cmd /c "`"$Bin\pg_ctl.exe`" -D `"$Raiz\pgdata`" -l `"$Raiz\pg.txt`" -o `"-p $PortaBanco`" -w start >nul 2>&1"
    if ($LASTEXITCODE -ne 0) { Get-Content "$Raiz\pg.txt" | Write-Host; throw "Postgres nao subiu." }
    & "$Bin\createdb.exe" -h 127.0.0.1 -p $PortaBanco -U postgres vertexerp
    if ($LASTEXITCODE -ne 0) { throw "createdb falhou." }

    Abrir-Servidor
    Sql "INSERT INTO categorias (nome, ativo, criado_em) VALUES ('antes da atualizacao', true, now())" | Out-Null

    Atualizar @("-SimularFalha") 2
    Conferir (Test-Path "$Raiz\VertexERP-Backend\antiga.txt") "a volta trouxe os arquivos antigos"
    Conferir ((Get-Content "$Raiz\versao.txt") -eq "0.0.0") "a volta trouxe o numero da versao"
    Conferir ((Sql "SELECT count(*) FROM pg_database WHERE datname LIKE 'vertexerp_antes_restauro_%'") -eq "1") "o banco foi restaurado do backup"
    Conferir ((Sql "SELECT count(*) FROM categorias WHERE nome = 'antes da atualizacao'") -eq "1") "os dados continuam la"
    Abrir-Servidor

    Atualizar @() 0
    Conferir (-not (Test-Path "$Raiz\VertexERP-Backend\antiga.txt")) "a atualizacao trocou os arquivos"
    Conferir ((Get-Content "$Raiz\versao.txt") -eq (Get-Content "$Pasta\versao.txt")) "a versao nova ficou gravada"
    $saida = 0
} catch {
    Write-Host "PACOTE REPROVADO: $_" -ForegroundColor Red
} finally {
    if (Test-Path "$Raiz\pgdata\postmaster.pid") { & "$Bin\pg_ctl.exe" -D "$Raiz\pgdata" -m fast stop | Out-Null }
    # so' o atalho: apagar recursivo entraria no Postgres de verdade
    if (Test-Path "$Raiz\postgres-portable") { [IO.Directory]::Delete("$Raiz\postgres-portable") }
    [IO.Directory]::Delete("\\?\$Raiz", $true)
}
exit $saida
