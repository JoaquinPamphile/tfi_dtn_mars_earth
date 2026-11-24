"""Almacenamiento privado de cuerpos observados; sin motor ni manifiestos."""
from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile

from experiments.canonical import jsonable
from experiments.experiment_bank_result import _result_remainder
from experiments.publication import canonical_json_encoder


class BankResultSpool:
    """El banco indexado conserva sus fragmentos hasta confirmar el checkpoint.

    La publicación directa mantiene su limpieza previa al enlace y su cierre
    habitual. Las interrupciones conservan el último estado que alcanzó el disco.
    """

    def __init__(self, target: Path, *, retain_until_checkpoint: bool = False):
        self.target = target
        self.retain_until_checkpoint = retain_until_checkpoint
        self.directory: Path | None = None
        self.fragments: list[Path] = []
        self.assembled: Path | None = None
        self.error: str | None = None
        self.cleanup_error: str | None = None
        self.published = False
        try:
            self.directory = Path(tempfile.mkdtemp(prefix='.e2-spool-', dir=target.parent))
        except OSError as exc:
            self.fail('creación privada', exc)

    def fail(self, stage, exc):
        if self.error is None:
            self.error = f'{stage}: {type(exc).__name__}: {exc}'

    def append(self, index, result):
        if self.error is not None:
            return
        path = self.directory / f'{index:04d}.fragment'
        created = False
        try:
            with path.open('x', encoding='utf-8', newline='\n') as stream:
                created = True
                _write_fragment(stream, result)
        except (OSError, TypeError, ValueError) as exc:
            self.fail(f'fragmento {index}', exc)
            if created:
                try:
                    path.unlink(missing_ok=True)
                except OSError as cleanup:
                    self.cleanup_error = f'fragmento incompleto {path}: {cleanup}'
            if not self.retain_until_checkpoint:
                self._clean_fragments()
        else:
            self.fragments.append(path)

    def _clean_fragments(self):
        errors = []
        for path in self.fragments:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                errors.append(str(exc))
        if self.directory is not None:
            try:
                self.directory.rmdir()
                self.directory = None
            except FileNotFoundError:
                self.directory = None
            except OSError as exc:
                errors.append(str(exc))
        if errors:
            self.cleanup_error = 'limpieza privada: ' + '; '.join(errors)
            self.fail('limpieza privada', OSError('; '.join(errors)))
        return not errors

    def _compose(self, stream, metadata, single_body=None):
        encoder = canonical_json_encoder()
        keys = sorted((*metadata, 'run_results'))
        stream.write('{\n')
        for position, key in enumerate(keys):
            stream.write('  ' + json.dumps(key) + ': ')
            if key == 'run_results':
                stream.write('[\n')
                if single_body is not None:
                    stream.write('    ')
                    single_body(stream)
                    stream.write('\n')
                else:
                    for i, path in enumerate(self.fragments):
                        stream.write('    ')
                        with path.open(encoding='utf-8') as source:
                            for chunk in iter(lambda: source.read(65536), ''):
                                stream.write(chunk.replace('\n', '\n    '))
                        stream.write(',\n' if i + 1 < len(self.fragments) else '\n')
                stream.write('  ]')
            else:
                for chunk in encoder.iterencode(metadata[key]):
                    stream.write(chunk.replace('\n', '\n  '))
            stream.write(',\n' if position + 1 < len(keys) else '\n')
        stream.write('}\n')

    def publish(self, metadata):
        self._publish(metadata, self._compose)

    def publish_single(self, metadata, result):
        """Publica un único resultado ya validado sin crear un fragmento aparte."""
        if self.fragments:
            raise ValueError('la publicación directa no admite fragmentos previos')

        def compose(stream, document):
            self._compose(
                stream, document,
                single_body=lambda output: _write_fragment(output, result, prefix='    '),
            )

        self._publish(metadata, compose)

    def _publish(self, metadata, compose):
        if self.error is not None:
            return
        stage = 'composición'
        try:
            fd, name = tempfile.mkstemp(prefix=f'.{self.target.name}.', suffix='.tmp', dir=self.target.parent)
            self.assembled = Path(name)
            try:
                stream = os.fdopen(fd, 'w', encoding='utf-8', newline='\n')
            except BaseException:
                os.close(fd)
                raise
            with stream:
                compose(stream, metadata)
            if not self.retain_until_checkpoint and not self._clean_fragments():
                return
            stage = 'enlace exclusivo'
            os.link(self.assembled, self.target)
            self.published = True
            if not self.retain_until_checkpoint:
                try:
                    self.assembled.unlink()
                    self.assembled = None
                except OSError as exc:
                    self.cleanup_error = f'limpieza tras publicación: {exc}'
        except (OSError, TypeError, ValueError) as exc:
            self.fail(stage, exc)

    def close(self):
        self._clean_fragments()
        if self.assembled is not None:
            try:
                self.assembled.unlink(missing_ok=True)
                self.assembled = None
            except OSError as exc:
                self.cleanup_error = f'limpieza de composición: {exc}'
                self.fail('limpieza de composición', exc)


def _write_fragment(stream, result, *, prefix=''):
    """Escribe la forma canónica de un resultado, materializando un evento por vez."""
    encoder = canonical_json_encoder()
    if result is None:
        stream.write(encoder.encode({'result': None}).replace('\n', '\n' + prefix))
        return

    scalars = _result_remainder(result, include_events=False)
    stream.write('{\n' + prefix + '  "result": {\n')
    field_indent = prefix + '    '
    event_indent = prefix + '      '
    for index, key in enumerate(sorted((*scalars, 'events'))):
        if index:
            stream.write(',\n')
        stream.write(field_indent + encoder.encode(key) + ': ')
        if key != 'events':
            stream.write(encoder.encode(scalars[key]))
            continue
        stream.write('[')
        for event_index, event in enumerate(result.events):
            stream.write(',\n' if event_index else '\n')
            document = encoder.encode(jsonable(asdict(event)))
            stream.write(event_indent + document.replace('\n', '\n' + event_indent))
        if result.events:
            stream.write('\n' + field_indent)
        stream.write(']')
    stream.write('\n' + prefix + '  }\n' + prefix + '}')
