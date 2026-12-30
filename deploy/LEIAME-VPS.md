# Auto-hospedagem num VPS — kit de instalação

Coloca o **Onde está o buraco** no ar, com HTTPS, em qualquer VPS Ubuntu
(22.04/24.04) ou Debian 12 — RackNerd, Hetzner, Oracle, DigitalOcean etc.
Custo de referência: RackNerd ~US$ 11/**ano**; Oracle Always Free R$ 0.

## Instalação (5 minutos)

1. Crie o VPS escolhendo a imagem **Ubuntu 22.04 ou 24.04**. Anote o IP.
2. Conecte por SSH (no Windows, o PowerShell tem ssh embutido):

   ```
   ssh root@SEU-IP
   ```

3. Rode o instalador:

   ```bash
   git clone https://github.com/celibertojr/Aonde-esta-o-buraco.git /opt/ondeburaco
   sudo bash /opt/ondeburaco/deploy/setup_vps.sh
   ```

   Com domínio próprio (o DNS já deve apontar para o IP do VPS):

   ```bash
   sudo bash /opt/ondeburaco/deploy/setup_vps.sh meudominio.com.br
   ```

4. Fim. O endereço aparece na última linha (`https://...`). Sem domínio, o
   kit usa `SEU-IP.sslip.io` — DNS público gratuito que dispensa cadastro.

O instalador é **idempotente**: rodar de novo só atualiza (não apaga dados).

## O que fica instalado

| Peça | Papel |
|---|---|
| serviço `ondeburaco` | uvicorn/FastAPI; inicia no boot e reinicia se cair |
| Caddy | HTTPS automático (Let's Encrypt) na frente do app |
| `/var/lib/ondeburaco/` | banco `buracos.db` + caches do IBGE (fora do código) |
| `/etc/ondeburaco.env` | `SECRET_KEY` gerada na 1ª execução (não versionada) |
| timer `ondeburaco-backup` | backup diário do banco; guarda os 14 mais recentes |

## Dia a dia

```bash
sudo bash /opt/ondeburaco/deploy/atualizar.sh   # puxa código novo e reinicia
journalctl -u ondeburaco -f                     # logs ao vivo
ls /var/lib/ondeburaco/backups/                 # backups diários
sudo systemctl restart ondeburaco               # reinício manual
```

Restaurar um backup:

```bash
sudo systemctl stop ondeburaco
sudo cp /var/lib/ondeburaco/backups/buracos-AAAA-MM-DD.db /var/lib/ondeburaco/buracos.db
sudo chown www-data:www-data /var/lib/ondeburaco/buracos.db
sudo systemctl start ondeburaco
```

## Notas por provedor

- **Oracle Cloud (Always Free):** além do script, libere as portas no painel:
  Networking → Virtual Cloud Network → Security List → **Ingress Rules** para
  TCP 80 e 443 (origem 0.0.0.0/0). As imagens da Oracle também trazem regras
  de iptables próprias; se o site não abrir, rode:

  ```bash
  sudo iptables -I INPUT -p tcp --dport 80 -j ACCEPT
  sudo iptables -I INPUT -p tcp --dport 443 -j ACCEPT
  sudo netfilter-persistent save
  ```

- **RackNerd/Hetzner/DO:** nada além do script.
- **HTTPS no `sslip.io` falhou?** É raro (limite de certificados do domínio
  compartilhado). Solução: use um domínio próprio (Registro.br, R$ 40/ano) e
  rode o script de novo passando o domínio.

## Segurança básica do VPS

O kit já ativa o firewall (só SSH/80/443). Duas melhorias que valem a pena:
trocar a senha root por **chave SSH** (o provedor costuma oferecer no painel)
e manter o sistema atualizado de tempos em tempos
(`sudo apt update && sudo apt upgrade -y`).
