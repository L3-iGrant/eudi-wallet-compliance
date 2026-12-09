"""The RFC 3161 client and the cb-ades command, against the dummy TSA
behind HTTP."""

from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)

from cb_ades import Rfc3161Token, TimestampError
from cb_ades.cli import main
from cb_ades.tsa import http_timestamper


def test_the_client_gets_a_token_over_http(tsa_url):
    token = Rfc3161Token.parse(http_timestamper(tsa_url)(b"data"))

    assert token.covers(b"data")
    assert token.certificates[0].subject.rfc4514_string() == "CN=Test TSA"


def test_a_server_that_is_not_a_tsa_is_reported(tmp_path):
    import pytest

    with pytest.raises(TimestampError, match="did not answer"):
        http_timestamper("http://127.0.0.1:9/tsr")(b"data")


def write_material(tmp_path, alice, ca):
    key = tmp_path / "key.pem"
    key.write_bytes(
        alice.key.private_bytes(
            Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
        )
    )
    cert = tmp_path / "cert.pem"
    cert.write_bytes(alice.certificate.public_bytes(Encoding.PEM))
    root = tmp_path / "ca.pem"
    root.write_bytes(ca.certificate.public_bytes(Encoding.PEM))
    payload = tmp_path / "document.txt"
    payload.write_bytes(b"the document")
    return key, cert, root, payload


def test_sign_verify_and_inspect_a_b_lta_signature(
    tmp_path, alice, ca, tsa_url, capsys
):
    key, cert, root, payload = write_material(tmp_path, alice, ca)
    out = tmp_path / "document.cbades"

    assert (
        main(
            [
                "sign",
                str(payload),
                "--key",
                str(key),
                "--cert",
                str(cert),
                "--chain",
                str(root),
                "--level",
                "B-LTA",
                "--tsa",
                tsa_url,
                "--commitment",
                "http://uri.etsi.org/01903/v1.2.2#ProofOfApproval",
                "--country",
                "SE",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    assert "B-LTA, signed by CN=Alice" in capsys.readouterr().out

    assert (
        main(
            ["verify", str(out), "--trust-root", str(root), "--level", "B-LTA"]
        )
        == 0
    )
    printed = capsys.readouterr().out
    assert "B-LTA, signed by CN=Alice" in printed
    assert "  sigTst: " in printed and "  arcTst: " in printed
    assert "trusted: path of 1 certificate(s)" in printed

    assert main(["inspect", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "COSE_Sign1, tagged" in printed
    assert "commitments:" in printed
    assert "  sigTst: " in printed and "  valData: 1 certificate(s)" in printed


def test_a_detached_signature_needs_its_payload_on_the_command_line(
    tmp_path, alice, ca, capsys
):
    key, cert, root, payload = write_material(tmp_path, alice, ca)
    out = tmp_path / "document.cbades"

    assert (
        main(
            [
                "sign",
                str(payload),
                "--key",
                str(key),
                "--cert",
                str(cert),
                "--detached",
                "-o",
                str(out),
            ]
        )
        == 0
    )
    assert main(["verify", str(out), "--payload", str(payload)]) == 0
    assert main(["verify", str(out)]) == 1
    assert "detached" in capsys.readouterr().err


def test_a_level_above_b_b_needs_a_tsa(tmp_path, alice, ca, capsys):
    key, cert, root, payload = write_material(tmp_path, alice, ca)

    assert (
        main(
            [
                "sign",
                str(payload),
                "--key",
                str(key),
                "--cert",
                str(cert),
                "--level",
                "B-T",
            ]
        )
        == 1
    )
    assert "--tsa" in capsys.readouterr().err
