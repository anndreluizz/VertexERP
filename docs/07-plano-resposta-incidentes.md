# Plano de resposta a incidentes de segurança

Quando usar: suspeita de vazamento de dados de clientes, acesso por quem não devia,
celular/PC perdido ou roubado, senha ou chave exposta, ou qualquer comportamento
estranho nas vendas, no caixa ou nos clientes.

Responsável pela decisão: o dono da loja (administrador do sistema). Anote aqui o
contato de quem ajuda na parte técnica: _______________________

## 1. Identificar (primeiros 15 minutos)

Anote **antes de mexer em qualquer coisa**: data e hora, quem percebeu, o que
percebeu e em qual aparelho. Sem isso a investigação perde o rastro.

Onde procurar sinais:
- **Auditoria do sistema:** `GET /auditoria/` (só administrador) lista quem fez ações
  sensíveis, quando e de qual IP.
- **Sessões abertas:** `GET /auth/sessoes` mostra os aparelhos logados **da própria conta**
  (um administrador não vê as sessões de outro usuário: para isso, desative o usuário ou
  redefina a senha dele, que derruba todas as sessões).
- **Log do servidor:** `logs/vertex.log` e `backend_log.txt`, na pasta de instalação
  (`C:\servidor`).
- **Backups:** os dumps horários mostram o estado do banco em cada hora.

Perguntas que definem a gravidade:
1. Houve acesso a dados pessoais de clientes (CPF, telefone, e-mail, endereço)?
2. Houve alteração de dinheiro (vendas, caixa, contas a pagar)?
3. Uma senha, chave ou token foi exposto?

## 2. Conter (sem apagar nada)

Faça só o necessário para parar o dano. **Não apague registros nem formate o PC:**
eles são a evidência.

| Situação | Ação |
|---|---|
| Aparelho perdido ou roubado | Entrar com a própria conta em outro aparelho e encerrar a sessão dele em *Sessões abertas*, ou trocar a senha da conta |
| Funcionário suspeito ou desligado | Desativar o usuário (a sessão cai na hora) e redefinir a senha dele |
| Senha de usuário exposta | Redefinir a senha (derruba as sessões abertas dele) |
| Suspeita de token roubado ou chave exposta | Trocar `SECRET_KEY` no `.env` e reiniciar o Vertex: **todos** os logins caem e cada um entra de novo. **Atenção:** a senha do e-mail (SMTP) e o token do WhatsApp são cifrados com essa chave e passam a ler como vazios; digite-os de novo em Configurações |
| Senha do e-mail (SMTP) ou token do WhatsApp expostos | Trocar nos provedores e atualizar em Configurações |
| Senha do banco exposta | Trocar a senha do Postgres e `DB_PASSWORD` no `.env` |

Se o 2FA obrigatório para administradores estiver ligado e o e-mail (SMTP) parar de funcionar,
nenhum admin consegue entrar. Saída: no Postgres do servidor, rode
`UPDATE configuracoes SET exigir_2fa_admin = false;`, entre, conserte o e-mail e ligue de novo.

Se o PC servidor foi acessado por estranhos: desligue o acesso remoto
(Tailscale) até concluir a investigação.

## 3. Investigar

1. Copie para uma pasta à parte: a auditoria, `logs/vertex.log`, `backend_log.txt` e
   o último dump de backup **anterior** ao incidente.
2. Descubra o período: da primeira ação estranha até a contenção.
3. Liste o que foi exposto: quais clientes, quais campos, quantos registros.
4. Descubra a causa: senha fraca ou repetida, aparelho perdido, acesso indevido de
   funcionário, arquivo de backup compartilhado ou outra.

## 4. Recuperar

- **Dados alterados ou apagados:** restaurar com `restaurar_backup.ps1` (o banco atual
  é preservado com o nome `vertexerp_antes_restauro_<data>`). Escolha um backup
  anterior ao incidente e lembre que tudo lançado depois dele é perdido.
- **Credenciais:** troque todas as senhas que podem ter sido vistas e confira o
  *Gerenciar Usuários*, procurando contas que você não criou ou permissões novas.
- Só volte ao normal depois de confirmar que a causa foi corrigida.

## 5. Registrar as evidências

Guarde numa pasta do incidente: linha do tempo, prints, cópias dos logs e da
auditoria, lista do que foi exposto e as ações tomadas, com data e hora. Não edite
os arquivos originais.

## 6. Comunicar (LGPD)

Se houve acesso indevido a **dados pessoais** com risco relevante para os titulares
(clientes), a LGPD (art. 48) exige comunicar a **ANPD** e os **titulares afetados**.

- **Prazo:** a regulamentação da ANPD (Resolução CD/ANPD nº 15/2024) fixa 3 dias úteis
  a partir do conhecimento do incidente. Confirme a regra vigente no site da ANPD.
- **O que informar:** o que aconteceu, quais dados e quantos titulares, quando,
  riscos, o que já foi feito e um contato.
- **Aos clientes:** linguagem simples, dizendo o que mudou e o que eles devem fazer
  (por exemplo, desconfiar de contatos pedindo dinheiro em nome da loja).
- Vazamento só de dados da própria loja, sem dados pessoais, normalmente não exige
  comunicação à ANPD, mas o registro do item 5 continua valendo.

## 7. Depois do incidente

Em até uma semana: escrever o que falhou, o que funcionou e uma correção concreta.
Atualizar este plano com o que faltou.
