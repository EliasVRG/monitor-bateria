# Monitor de Bateria

Janela GTK4 (libadwaita) para Linux que mostra a bateria de:

- **Fone Havit H2015 Pro**: no modo **2.4G** (dongle) e no modo **Bluetooth**
- **Mouse sem fio com receptor Compx 2.4G** (`25a7:fa61`): experimental

Atualiza a cada 30 s e avisa com notificação quando algo fica abaixo de 20%.

![ícone](icone.svg)

## Instalação

```sh
git clone git@github.com:EliasVRG/monitor-bateria.git
cd monitor-bateria
./instalar.sh --autostart     # sem --autostart, não abre sozinho no login
```

O instalador:

1. instala `python3-gi`, `gir1.2-gtk-4.0` e `gir1.2-adw-1`, se faltarem (Debian/Ubuntu/Pop!_OS);
2. copia `70-monitor-bateria.rules` para `/etc/udev/rules.d/` (pede a senha do sudo).
   A regra libera **só** o receptor do mouse e o dongle do fone para o usuário logado;
3. instala o ícone e o atalho **Bateria** no menu de aplicativos.

Depois de instalar, **tire e recoloque** o receptor do mouse e o dongle do fone (ou reinicie)
para a permissão valer.

Para desinstalar: `./instalar.sh --remover`

## Como a bateria é lida

### Fone Havit H2015 Pro (`373b:11cb`)

| Modo | De onde vem | Quando atualiza |
|---|---|---|
| 2.4G (dongle) | porta serial do dongle (`/dev/ttyACM*`) | quando o fone **liga/conecta** ao dongle |
| Bluetooth | UPower/BlueZ (padrão do Linux) | continuamente |

O dongle tem uma porta serial (CDC ACM). Quando o fone se conecta, ele envia:

```
03 02 a1             fone ligou
03 02 a3             fone conectou ao dongle
04 00 83 00 XX       bateria: XX = porcentagem (0x28 = 40%)
04 00 83 00 e4       cabo de carga ligado: repetido a cada ~10 s por ~1 min (NÃO é a porcentagem)
```

No 2.4G o dongle só informa a bateria quando o fone conecta e quando o cabo de carga é
retirado. **Para atualizar, desligue e ligue o fone.** Enquanto carrega, a janela mantém a
última porcentagem real e mostra "⚡ carregando" até o cabo sair.

No Bluetooth, o fone informa a bateria em passos de 10%, arredondando para cima
(40% real aparece como 50%).

### Mouse (receptor Compx `25a7:fa61`)

Lê o *feature report* 6 do receptor (`06 00 02 64 64 64 cf 03`). A hipótese é que `0x64`
(= 100) seja a bateria, mas **ainda não foi confirmado**: o valor não muda com o mouse
desligado e só vai ser confirmado se cair conforme a pilha gastar. Por isso aparece como
"experimental". A janela também mostra se o mouse está em uso (pelo último movimento).

Nada é escrito nos dispositivos: o programa **só lê**.

## Arquivos

| Arquivo | O que é |
|---|---|
| `app.py` | a janela |
| `dispositivos.py` | leitura do mouse e do fone |
| `70-monitor-bateria.rules` | regra udev de permissão |
| `instalar.sh` | instalador |
| `icone.svg` | ícone |
| `ferramentas/sniff.py` | escuta o tráfego HID bruto (para investigar outros dispositivos) |

Os registros ficam em `~/.local/share/monitor-bateria/` (botão de pasta na janela).
