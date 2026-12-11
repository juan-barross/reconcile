import typer
from rich.console import Console
from rich.table import Table

from reconcile import (
    agente,
    amostra,
    auditoria,
    avaliacao,
    crescimento,
    painel,
    projeto_dbt,
    quebras,
    reuniao,
    semantica,
    veredito,
)
from reconcile import baixar as kaggle
from reconcile import carregar as carga
from reconcile.agente import Versao
from reconcile.caminhos import Caminhos, caminhos_amostra, caminhos_reais
from reconcile.formato import numero

app = typer.Typer(help="Por que as áreas da Olist têm números diferentes.", no_args_is_help=True)
console = Console()
MES = "2018-03"
OPCAO_MES = typer.Option(MES, help="Mês no formato AAAA-MM.")
OPCAO_VERSAO = typer.Option(Versao.B, case_sensitive=False)


def avisar_pronto(o_que: str, onde) -> None:
    console.print(f"[green]{o_que} em {onde}[/]")


@app.callback()
def main(
    ctx: typer.Context,
    usar_amostra: bool = typer.Option(False, "--amostra", help="Usa a amostra."),
) -> None:
    ctx.obj = caminhos_amostra() if usar_amostra else caminhos_reais()


@app.command("baixar", help="Baixa os CSVs da Olist (ou gera a amostra sintética).")
def cmd_baixar(ctx: typer.Context) -> None:
    caminhos: Caminhos = ctx.obj
    obter = amostra.escrever if caminhos.amostra else kaggle.baixar
    avisar_pronto(f"{len(obter(caminhos.csv_dir))} CSVs", caminhos.csv_dir)


@app.command("carregar", help="Carrega os CSVs no esquema raw do DuckDB.")
def cmd_carregar(ctx: typer.Context) -> None:
    caminhos: Caminhos = ctx.obj
    tabela = Table("tabela raw", "linhas", title=f"Carga em {caminhos.db_path}")
    for item in carga.carregar(caminhos.csv_dir, caminhos.db_path):
        tabela.add_row(item.tabela, numero(item.linhas))
    console.print(tabela)


@app.command("auditar", help="Checa chaves, órfãos e datas da camada raw.")
def cmd_auditar(ctx: typer.Context) -> None:
    avisar_pronto(
        "Auditoria", auditoria.auditar(ctx.obj.db_path, ctx.obj.docs_dir / "auditoria.md")
    )


@app.command("dbt", help="Roda dbt build: modelos e testes.")
def cmd_dbt(ctx: typer.Context) -> None:
    projeto_dbt.apagar_resultados()
    codigo = projeto_dbt.dbt(ctx.obj.db_path, "build", "--quiet").returncode
    if codigo != 0:
        console.print(f"[red]dbt build terminou com código {codigo}[/]")
    try:
        resultados = projeto_dbt.resultados()
    except FileNotFoundError:
        console.print("[red]dbt build não gerou run_results.json nesta execução[/]")
        raise typer.Exit(1) from None
    passaram = sum(resultado["status"] in ("success", "pass") for resultado in resultados)
    cor = "green" if codigo == 0 else "red"
    console.print(f"[{cor}]dbt build: {passaram} de {len(resultados)} passaram[/]")
    if codigo != 0:
        raise typer.Exit(1)


@app.command("reuniao", help="A resposta de cada área e as pontes entre elas.")
def cmd_reuniao(ctx: typer.Context, mes: str = OPCAO_MES) -> None:
    caminhos: Caminhos = ctx.obj
    avisar_pronto(
        "Reunião", reuniao.gerar(caminhos.db_path, caminhos.docs_dir / "a_reuniao.md", mes)
    )


@app.command("painel", help="As métricas do contrato, mês a mês.")
def cmd_painel(ctx: typer.Context) -> None:
    avisar_pronto("Painel", painel.gerar(ctx.obj.db_path, ctx.obj.docs_dir))


@app.command("metricas", help="As métricas do contrato pelo MetricFlow.")
def cmd_metricas(ctx: typer.Context, mes: str = OPCAO_MES) -> None:
    tabela = Table("métrica", mes, title="mf query")
    for metrica, valor in semantica.por_mes(ctx.obj.db_path, mes).items():
        tabela.add_row(metrica, numero(valor, painel.casas(metrica)))
    console.print(tabela)


@app.command("quebrar", help="Reintroduz cada divergência numa cópia e mostra o teste que a pega.")
def cmd_quebrar(ctx: typer.Context) -> None:
    caminhos: Caminhos = ctx.obj
    origem = "a amostra sintética" if caminhos.amostra else "o dado real da Olist"
    saida, resultados = quebras.gerar(
        caminhos.db_path, caminhos.docs_dir / "o_dia_que_mexeram_na_origem.md", origem
    )
    for resultado in resultados:
        cor = "green" if resultado.se_comportou else "red"
        nome, falhas = resultado.cenario.nome, len(resultado.falhas)
        console.print(f"[{cor}]{nome}: {falhas} teste(s) falharam[/]")
    avisar_pronto("Relatório", saida)
    if not all(resultado.se_comportou for resultado in resultados):
        raise typer.Exit(1)


@app.command("crescimento", help="Valor por lead, ativação e Growth Review.")
def cmd_crescimento(ctx: typer.Context) -> None:
    avisar_pronto("Growth Review", crescimento.gerar(ctx.obj.db_path, ctx.obj.docs_dir))


@app.command("perguntar", help="Pergunta ao agente (A: SQL no raw; B: métricas do contrato).")
def cmd_perguntar(
    ctx: typer.Context,
    pergunta: str,
    versao: Versao = OPCAO_VERSAO,
) -> None:
    console.print(agente.perguntar(pergunta, versao, ctx.obj.db_path).texto)


@app.command("avaliar", help="Avalia as versões A e B do agente contra o painel (pede chave).")
def cmd_avaliar(ctx: typer.Context) -> None:
    caminhos: Caminhos = ctx.obj
    avisar_pronto(
        "Avaliação", avaliacao.gerar_relatorio(caminhos.db_path, caminhos.docs_dir / "agente.md")
    )


@app.command("gerar-perguntas", help="Gera as perguntas da avaliação a partir da camada única.")
def cmd_gerar_perguntas(ctx: typer.Context) -> None:
    avisar_pronto("Perguntas", avaliacao.gerar_perguntas(ctx.obj.db_path))


@app.command("veredito", help="Confere se as pontes entre as áreas fecham.")
def cmd_veredito(ctx: typer.Context, mes: str = OPCAO_MES) -> None:
    caminhos: Caminhos = ctx.obj
    resultado = veredito.checagens(caminhos.db_path, mes)
    tabela = Table("checagem", "números", "fecha?", title=f"Veredito de {mes}")
    for checagem in resultado:
        tabela.add_row(
            checagem.nome, checagem.valores, "[green]sim[/]" if checagem.fecha else "[red]não[/]"
        )
    console.print(tabela)
    avisar_pronto("Veredito", veredito.escrever(resultado, caminhos.docs_dir / "veredito.md", mes))
    if not all(checagem.fecha for checagem in resultado):
        raise typer.Exit(1)


@app.command("tudo", help="Baixa, carrega, audita, roda o dbt e gera os relatórios.")
def cmd_tudo(ctx: typer.Context) -> None:
    passos = [
        (cmd_baixar, {}),
        (cmd_carregar, {}),
        (cmd_auditar, {}),
        (cmd_dbt, {}),
        (cmd_painel, {}),
        (cmd_crescimento, {}),
        (cmd_reuniao, {"mes": MES}),
        (cmd_veredito, {"mes": MES}),
    ]
    for passo, argumentos in passos:
        console.rule(passo.__name__.removeprefix("cmd_"))
        passo(ctx, **argumentos)
