# AssentaMais — Produção e Estoque

Sistema web de controle de matérias-primas, fórmulas, produção por batelada, estoque acabado, recebimentos por nota fiscal e romaneios.

## Iniciar

1. Descompacte o arquivo.
2. Copie `.env.example` para `.env` e altere `SECRET_KEY` para uma chave privada longa.
3. Execute `docker compose up --build -d`.
4. Abra `http://localhost:8080`. A API fica em `http://localhost:8000/docs`.

O PostgreSQL mantém os dados no volume `postgres_data`. Para atualização de uma instalação existente, preserve o volume; a versão inclui migrações aditivas e não apaga os registros.

## Primeiro acesso

- Usuário: `admin`
- Senha temporária: `123456`

Altere a senha no primeiro acesso. Cadastre usuários de gerente e produção no menu Usuários. Gerentes administram cadastros e fórmulas; usuários de produção registram produção e movimentos.

## Fluxo operacional

1. Cadastre matérias-primas, unidade e estoque mínimo; cadastre fornecedores e veículos.
2. Registre recebimentos de insumos com NF, fornecedor e lote.
3. Cadastre ou revise produtos e crie a fórmula de cada produto, informando consumo para uma batelada de 100 sacos.
4. Lance a produção. O sistema verifica o saldo, baixa os insumos da fórmula e adiciona os sacos ao estoque acabado. Fórmula ausente ou saldo insuficiente bloqueia o lançamento.
5. Crie romaneios para clientes e informe um ou mais produtos e quantidades. O sistema bloqueia saída acima do saldo; atualize as etapas e registre o empilhador que conferiu antes de finalizar.
6. Registre perdas e avarias com justificativa. Correções e cancelamentos ficam no histórico.

## Observações de configuração

- O questionário não forneceu quantidades reais de matérias-primas nas fórmulas. Por isso, o sistema não inventa receitas: cadastre os valores confirmados pela empresa antes de produzir.
- A lista de produtos do questionário é pré-cadastrada quando o banco está vazio. Variantes e códigos podem ser ajustados pelo gerente.
- Relatórios oferecem períodos diário, últimos 7 dias, mensal e anual, com exportação CSV compatível com Excel e impressão/salvamento em PDF pelo navegador.
- O sistema inicia com credenciais temporárias conhecidas. Defina `SECRET_KEY` e troque a senha inicial antes de disponibilizar na rede.

## Serviços

- `backend/`: FastAPI, SQLAlchemy e PostgreSQL.
- `frontend/`: interface responsiva servida pelo Nginx.
- `docker-compose.yml`: banco persistente, API e interface.
