from reconcile import painel


def test_painel_tem_graficos(db_amostra_staging, tmp_path):
    painel.gerar(db_amostra_staging, tmp_path)
    assert (tmp_path / "img" / "painel_lojistas.png").exists()
    assert (tmp_path / "img" / "painel_receita.png").exists()


def test_painel_tem_uma_linha_por_mes_com_dados(db_amostra_staging, tmp_path):
    texto = painel.gerar(db_amostra_staging, tmp_path).read_text(encoding="utf-8")
    meses = [linha.split(" | ")[0][2:] for linha in texto.splitlines() if "/2018 |" in linha]
    assert meses == ["jan/2018", "fev/2018", "mar/2018", "abr/2018", "mai/2018"]
