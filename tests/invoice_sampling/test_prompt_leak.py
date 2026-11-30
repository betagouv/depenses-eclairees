from invoice_sampling.prompt_leak import clean_nom_poste, clean_prompt_leak, is_prompt_leak


def test_clean_prompt_leak_note_facture():
    raw = "maintenance;dominante;;;;;[{\"role\": \"system\", \"content\": \"# RÔLE\"}"
    assert clean_prompt_leak(raw) == "maintenance;dominante"


def test_clean_nom_poste_pipe_tail():
    raw = (
        "Commande d'achat n°1 .|Facture montants|||EA|13770.62||"
        '[{"role": "system", "content": "# RÔLE"}]'
    )
    assert clean_nom_poste(raw) == "Commande d'achat n°1 ."


def test_is_prompt_leak():
    assert is_prompt_leak("foo Vous classez les postes d'une facture du secteur public bar")
    assert not is_prompt_leak("hebergement annuel")


def test_note_facture_pipes_unchanged():
    note = "Matériels d occasion || Transfert de propriété || || ||"
    assert clean_prompt_leak(note) == note
