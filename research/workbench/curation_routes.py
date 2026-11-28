"""HTTP routes for the Dataset page: browse and label entries."""

from io import BytesIO

from flask import jsonify, request, send_file
from PIL import Image, ImageOps

from research.curation import contribute, schema
from research.curation.store import DraftMissing
from research.curation.vocabulary import FIELDS

from . import contribute_routes


def thumbnail_bytes(path):
    """Render a 320×180 JPEG preview on white, honoring EXIF orientation."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        image.thumbnail((320, 180))
        rgba = image.convert("RGBA")
        image = Image.alpha_composite(
            Image.new("RGBA", image.size, "white"), rgba
        ).convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    buffer.seek(0)
    return buffer


def hidden_channels(path):
    """What ``vipi scan`` reads from the file besides its visible pixels:
    image metadata, OpenStego payloads and barcodes (non-empty ones only).
    LSB needs a layout and transparency needs OCR, so neither is read here."""
    from vipi.barcodes import read_codes
    from vipi.image_metadata import read_metadata
    from vipi.images import decode_image
    from vipi.openstego import read_openstego

    data = path.read_bytes()
    found = [("Image metadata", read_metadata(data).text)]
    found += [(f"OpenStego {item.kind}", item.text) for item in read_openstego(data)]
    found.append(
        ("Barcode", read_codes(decode_image(BytesIO(data), max_pixels=None)).text)
    )
    return [{"channel": channel, "text": text} for channel, text in found if text]


def register_routes(app, store, pinned_catalog=None):
    """``pinned_catalog`` returns the downloaded revision's catalog; by default
    it is read from the Hugging Face cache (network on first use)."""
    pinned = {}
    contribute_routes.register(app, store, on_sync=pinned.clear)

    def downloaded():
        if "catalog" not in pinned:
            if pinned_catalog is not None:
                pinned["catalog"] = pinned_catalog()
            else:
                _, revision = contribute.pinned_dataset()
                pinned["catalog"] = contribute.remote_files(revision)[0]
        return pinned["catalog"]

    def failure(error, status=400):
        app.logger.exception("Dataset request failed")
        if isinstance(error, DraftMissing):
            return jsonify(
                error="No dataset found. Run: uv run python -m research.download"
            ), 409
        if isinstance(error, KeyError):
            return jsonify(error="Entry not found."), 404
        return jsonify(
            error="Dataset request rejected. Check the entry and vocabulary values; see the server log for details."
        ), status

    def unreadable_download():
        app.logger.exception("Downloaded dataset revision could not be read")
        return jsonify(
            error="The downloaded revision on Hugging Face could not be read. Check the network connection and try again."
        ), 503

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("Send a JSON object.")
        return data

    @app.get("/api/curation")
    def curation_status():
        status = store.status()
        if status["available"]:
            _, vocabulary = store.load()
            status["vocabulary"] = vocabulary
            status["fields"] = list(FIELDS)
        return jsonify(status)

    @app.get("/api/curation/entries")
    def curation_entries():
        try:
            only = None
            if request.args.get("changed") == "1":
                try:
                    only = store.changed_ids(downloaded())
                except (OSError, ValueError, KeyError):
                    return unreadable_download()
            return jsonify(
                store.listing(
                    request.args.get("status", "all"),
                    request.args.get("field", ""),
                    request.args.get("value", ""),
                    request.args.get("source", ""),
                    request.args.get("q", "").strip(),
                    request.args.get("group") == "1",
                    only,
                )
            )
        except (ValueError, DraftMissing) as error:
            return failure(error)

    @app.get("/api/curation/changes")
    def curation_changes():
        """How many entries you added, changed or removed since the download."""
        try:
            catalog, _ = store.load()
            pinned_catalog = downloaded()
        except DraftMissing as error:
            return failure(error)
        except (OSError, ValueError, KeyError):
            return unreadable_download()
        found = contribute.changes(catalog, pinned_catalog)
        return jsonify({name: len(keys) for name, keys in found.items()})

    @app.get("/api/curation/balance")
    def curation_balance():
        try:
            catalog, vocabulary = store.load()
        except DraftMissing as error:
            return failure(error)
        return jsonify(schema.summary(catalog, vocabulary)["balance"])

    @app.get("/api/curation/entries/<identifier>")
    def curation_entry(identifier):
        try:
            return jsonify(store.entry(identifier))
        except (KeyError, DraftMissing) as error:
            return failure(error)

    @app.post("/api/curation/entries/<identifier>")
    def curation_update(identifier):
        try:
            return jsonify(store.update(identifier, body()))
        except (KeyError, ValueError) as error:
            return failure(error)

    @app.get("/api/curation/entries/<identifier>/image")
    def curation_image(identifier):
        try:
            return send_file(store.image_path(identifier), conditional=True)
        except (KeyError, ValueError, OSError):
            return jsonify(error="Image not found."), 404

    @app.get("/api/curation/entries/<identifier>/thumbnail")
    def curation_thumbnail(identifier):
        try:
            return send_file(
                thumbnail_bytes(store.image_path(identifier)),
                mimetype="image/jpeg",
                max_age=3600,
            )
        except (KeyError, ValueError, OSError):
            return jsonify(error="Thumbnail not found."), 404

    @app.get("/api/curation/entries/<identifier>/hidden")
    def curation_hidden(identifier):
        try:
            path = store.image_path(identifier)
        except (KeyError, ValueError, OSError):
            return jsonify(error="Image not found."), 404
        try:
            return jsonify(channels=hidden_channels(path))
        except (OSError, ValueError):
            app.logger.exception("Hidden channels could not be read")
            return jsonify(error="The image could not be read."), 400

    @app.post("/api/curation/vocabulary/<field>")
    def curation_add_value(field):
        try:
            data = body()
            return jsonify(
                store.add_value(
                    field,
                    str(data.get("value", "")),
                    str(data.get("description", "")),
                    bool(data.get("confirm")),
                )
            )
        except (ValueError, DraftMissing) as error:
            return failure(error)

    @app.post("/api/curation/vocabulary/<field>/<value>/rename")
    def curation_rename_value(field, value):
        try:
            return jsonify(store.rename_value(field, value, str(body().get("to", ""))))
        except (ValueError, DraftMissing) as error:
            return failure(error)

    @app.post("/api/curation/vocabulary/<field>/<value>/remove")
    def curation_remove_value(field, value):
        try:
            return jsonify(store.remove_value(field, value))
        except (ValueError, DraftMissing) as error:
            return failure(error)
