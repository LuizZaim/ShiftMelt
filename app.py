import customtkinter as ctk
from tkinter import filedialog, messagebox
import yt_dlp
import os
import sys
import threading
import requests
import re
from io import BytesIO
from pathlib import Path
from moviepy import VideoFileClip, AudioFileClip, ColorClip
import static_ffmpeg
import ctypes
from PIL import Image


# --- CONFIGURAÇÃO DE CAMINHOS DO EXECUTÁVEL ---
def resource_path(relative_path):
    """Garante o acesso a arquivos como o logo.ico dentro do EXE."""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


# --- OTIMIZAÇÃO DE INTERFACE E CODECS ---
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass
static_ffmpeg.add_paths()


# --- IDENTIDADE VISUAL (cores tiradas do logo) ---
FUNDO = "#2B2233"
SUPERFICIE = "#3A2F45"
REALCE = "#4A3C57"
SELECIONADO = "#6E5484"
TEXTO = "#F4EFF7"
SUAVE = "#B7A9C2"
MENTA = "#8FE0A8"
MENTA_HOVER = "#A8EBBD"
TURQUESA = "#5FD0C5"
ERRO = "#FF9B9B"

QUALIDADES = ["1080p", "720p", "480p", "Só áudio (MP3)"]


def titulo(tamanho):
    return ("Bahnschrift SemiBold", tamanho)


def corpo(tamanho=14):
    return ("Segoe UI", tamanho)


def botao(master, text, command, **kw):
    """Botão secundário; o principal usa botao_principal."""
    estilo = dict(fg_color=SUPERFICIE, hover_color=REALCE, text_color=TEXTO, font=corpo(), height=40, corner_radius=8)
    estilo.update(kw)
    return ctk.CTkButton(master, text=text, command=command, **estilo)


def botao_principal(master, text, command):
    return botao(master, text, command, fg_color=MENTA, hover_color=MENTA_HOVER, text_color=FUNDO,
                 text_color_disabled=SUAVE, font=titulo(16), height=46, width=200)


def seletor(master, values, inicial):
    s = ctk.CTkSegmentedButton(master, values=values, font=corpo(), height=38, corner_radius=8,
                               fg_color=SUPERFICIE, unselected_color=SUPERFICIE, unselected_hover_color=REALCE,
                               selected_color=SELECIONADO, selected_hover_color=SELECIONADO, text_color=TEXTO)
    s.set(inicial)
    return s


class ShiftMeltUltra:
    def __init__(self, root):
        self.root = root
        self.root.title("ShiftMelt")
        self.root.geometry("920x620")
        self.root.minsize(820, 580)
        ctk.set_appearance_mode("dark")
        self.root.configure(fg_color=FUNDO)

        self.pasta_downloads = str(Path.home() / "Downloads")
        self.path_v = ""
        self.path_i = ""
        self.busy = False

        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        # --- MENU LATERAL ---
        menu = ctk.CTkFrame(root, fg_color=SUPERFICIE, corner_radius=0, width=200)
        menu.grid(row=0, column=0, rowspan=2, sticky="ns")
        menu.grid_propagate(False)
        menu.grid_columnconfigure(0, weight=1)
        menu.grid_rowconfigure(4, weight=1)

        marca = ctk.CTkLabel(menu, text="  ShiftMelt", font=titulo(22), text_color=TEXTO, compound="left")
        marca.grid(row=0, column=0, padx=16, pady=(22, 26), sticky="w")
        try:
            marca.configure(image=ctk.CTkImage(Image.open(resource_path("logo.ico")), size=(40, 40)))
        except OSError:
            pass

        # --- PÁGINAS ---
        area = ctk.CTkFrame(root, fg_color="transparent")
        area.grid(row=0, column=1, padx=32, pady=(24, 0), sticky="nsew")
        area.grid_columnconfigure(0, weight=1)
        area.grid_rowconfigure(0, weight=1)

        self.paginas, self.nav = {}, {}
        for linha, (nome, cabecalho) in enumerate([("YouTube", "Baixar do YouTube"),
                                                    ("Áudio e vídeo", "Converter áudio e vídeo"),
                                                    ("Imagens", "Converter imagens")], start=1):
            self.nav[nome] = botao(menu, nome, lambda n=nome: self.mostrar(n), anchor="w", fg_color="transparent")
            self.nav[nome].grid(row=linha, column=0, padx=12, pady=2, sticky="ew")
            pagina = ctk.CTkFrame(area, fg_color="transparent")
            pagina.grid(row=0, column=0, sticky="nsew")
            pagina.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(pagina, text=cabecalho, font=titulo(28), text_color=TEXTO).grid(
                row=0, column=0, pady=(0, 18), sticky="w")
            self.paginas[nome] = pagina

        botao(menu, "Abrir pasta Downloads", self.open_f, fg_color="transparent", border_width=1,
              border_color=SELECIONADO).grid(row=5, column=0, padx=12, pady=16, sticky="ew")

        # --- BARRA DE STATUS E PROGRESSO ---
        rodape = ctk.CTkFrame(root, fg_color="transparent")
        rodape.grid(row=1, column=1, padx=32, pady=(10, 18), sticky="ew")
        rodape.grid_columnconfigure(0, weight=1)
        self.status_bar = ctk.CTkLabel(rodape, text="Os arquivos são salvos na pasta Downloads.", font=corpo(13),
                                       text_color=SUAVE, anchor="w", justify="left", wraplength=600)
        self.status_bar.grid(row=0, column=0, sticky="ew")
        self.prog = ctk.CTkProgressBar(rodape, height=6, fg_color=SUPERFICIE, progress_color=SUPERFICIE)  # parada: sem ponto solto
        self.prog.grid(row=1, column=0, pady=(6, 0), sticky="ew")
        self.prog.set(0)

        self.setup_yt_page(self.paginas["YouTube"])
        self.v_fmt, self.btn_v, self.lbl_v, self.origem_v, self.hint_v = self.setup_converter(
            self.paginas["Áudio e vídeo"], "Escolher arquivo", self.sel_v, ["MP3", "MP4"], self.conv_v,
            "Um MP3 convertido para MP4 vira um vídeo de tela preta com o áudio.")
        self.i_fmt, self.btn_i, self.lbl_i, self.origem_i, self.hint_i = self.setup_converter(
            self.paginas["Imagens"], "Escolher imagem", self.sel_i, ["JPG", "PNG", "WEBP"], self.conv_i,
            "JPG não guarda transparência.")
        self.lbl_preview = ctk.CTkLabel(self.paginas["Imagens"], text="")
        self.lbl_preview.grid(row=5, column=0, pady=(16, 0), sticky="w")

        self.atualizar_botoes()
        self.mostrar("YouTube")

    # --- NAVEGAÇÃO E ESTADO ---
    def mostrar(self, nome):
        self.paginas[nome].tkraise()
        for n, b in self.nav.items():
            b.configure(fg_color=SELECIONADO if n == nome else "transparent")

    def atualizar_botoes(self):
        """Só libera uma ação quando há o que processar e nada está em andamento."""
        for btn, pronto in ((self.btn_yt, self.url_var.get().strip()), (self.btn_v, self.path_v),
                            (self.btn_i, self.path_i)):
            ativo = bool(pronto) and not self.busy
            btn.configure(state="normal" if ativo else "disabled", fg_color=MENTA if ativo else REALCE)

    def _start(self, fn, *args):
        if self.busy:
            return
        self.busy = True
        self.prog.configure(progress_color=TURQUESA)
        self.atualizar_botoes()
        threading.Thread(target=fn, args=args, daemon=True).start()

    def _done(self):
        self.busy = False
        self.prog.stop()
        self.prog.configure(mode="determinate")
        self.prog.set(0)
        self.prog.configure(progress_color=SUPERFICIE)
        self.atualizar_botoes()

    def _status(self, texto, cor=SUAVE):
        self.root.after(0, lambda: self.status_bar.configure(text=texto, text_color=cor))

    def _falha(self, resumo, ajuda, erro):
        msg = f"{resumo}. {ajuda}\n\nDetalhe: {erro}"
        self._status(f"{resumo}. {ajuda}", ERRO)
        self.root.after(0, lambda: messagebox.showerror("ShiftMelt", msg))

    # --- PÁGINA YOUTUBE ---
    def setup_yt_page(self, pagina):
        linha = ctk.CTkFrame(pagina, fg_color="transparent")
        linha.grid(row=1, column=0, sticky="ew")
        linha.grid_columnconfigure(0, weight=1)
        self.url_var = ctk.StringVar()
        # sem textvariable no CTkEntry: ele esconderia o texto de ajuda
        self.entry_url = ctk.CTkEntry(linha, placeholder_text="Cole o link do vídeo", height=42, font=corpo(),
                                      fg_color=SUPERFICIE, border_color=SELECIONADO, text_color=TEXTO,
                                      placeholder_text_color=SUAVE, corner_radius=8)
        self.entry_url.grid(row=0, column=0, sticky="ew")
        for evento in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            self.entry_url.bind(evento, lambda e: self.root.after(1, self.sync_url))
        self.entry_url.bind("<Return>", lambda e: self.download_yt())
        botao(linha, "Colar", self.colar, width=90, height=42).grid(row=0, column=1, padx=(8, 0))

        previa = ctk.CTkFrame(pagina, fg_color="transparent")
        previa.grid(row=2, column=0, pady=18, sticky="w")
        quadro = ctk.CTkFrame(previa, width=368, height=207, fg_color=SUPERFICIE, corner_radius=10)
        quadro.pack(side="left")
        quadro.pack_propagate(False)
        self.lbl_thumb = ctk.CTkLabel(quadro, text="A prévia do vídeo aparece aqui", text_color=SUAVE, font=corpo(13))
        self.lbl_thumb.pack(expand=True)
        self.lbl_video_title = ctk.CTkLabel(previa, text="", font=titulo(17), text_color=TEXTO, wraplength=210,
                                            justify="left", anchor="nw")
        self.lbl_video_title.pack(side="left", padx=16, anchor="n")

        self.q_fmt = seletor(pagina, QUALIDADES, "720p")
        self.q_fmt.grid(row=3, column=0, sticky="w")
        self.btn_yt = botao_principal(pagina, "Baixar", self.download_yt)
        self.btn_yt.grid(row=4, column=0, pady=(18, 0), sticky="w")

    def colar(self):
        try:
            texto = self.root.clipboard_get().strip()
        except Exception:
            self._status("A área de transferência não tem um link. Copie o endereço do vídeo e clique em Colar.")
            return
        self.entry_url.delete(0, "end")
        self.entry_url.insert(0, texto)
        self.sync_url()

    def sync_url(self):
        url = self.entry_url.get().strip()
        if url == self.url_var.get():
            return
        self.url_var.set(url)
        self.on_url_change()

    def on_url_change(self):
        url = self.url_var.get()
        self.atualizar_botoes()
        # label interno: limpar a imagem pelo CTkLabel deixa a anterior na tela
        self.lbl_thumb.configure(image=None, text="A prévia do vídeo aparece aqui")
        self.lbl_thumb._label.configure(image="")
        self.lbl_video_title.configure(text="")
        video_id_match = re.search(r"(?:v=|\/)([0-9A-Za-z_-]{11}).*", url)
        if video_id_match:
            video_id = video_id_match.group(1)
            threading.Thread(target=self._carregar_capa_force, args=(video_id, url), daemon=True).start()

    def _na_url(self, url, widget, **kw):
        """Aplica o resultado da prévia só se o link ainda for o mesmo."""
        self.root.after(0, lambda: self.url_var.get() == url and widget.configure(**kw))

    def _carregar_capa_force(self, video_id, full_url):
        try:
            thumb_url = f"https://img.youtube.com/vi/{video_id}/mqdefault.jpg"
            res = requests.get(thumb_url, timeout=5)
            res.raise_for_status()
            img_raw = Image.open(BytesIO(res.content))
            self._na_url(full_url, self.lbl_thumb, image=ctk.CTkImage(img_raw, size=(368, 207)), text="")
            with yt_dlp.YoutubeDL({'quiet': True, 'extract_flat': True, 'js_runtimes': {'deno': {}, 'node': {}}}) as ydl:
                info = ydl.extract_info(full_url, download=False)
                self._na_url(full_url, self.lbl_video_title, text=info.get('title', 'Vídeo identificado'))
        except Exception:
            self._na_url(full_url, self.lbl_video_title, text="Sem prévia para este link. Você ainda pode tentar baixar.")

    def download_yt(self):
        self.sync_url()
        url = self.url_var.get()
        if url:
            self._start(self._thread_yt, url, self.q_fmt.get())

    def _thread_yt(self, url, q):
        # Travado para MP4
        fmt = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
        if "1080p" in q:
            fmt = "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]"
        elif "720p" in q:
            fmt = "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]"
        elif "480p" in q:
            fmt = "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480][ext=mp4]"
        elif "MP3" in q:
            fmt = "bestaudio/best"

        opts = {
            'outtmpl': os.path.join(self.pasta_downloads, "%(title)s.%(ext)s"),
            'format': fmt,
            'merge_output_format': 'mp4',
            'progress_hooks': [self.hook],
            'concurrent_fragment_downloads': 5,
            'quiet': True,
            'js_runtimes': {'deno': {}, 'node': {}}  # YouTube exige um runtime JavaScript
        }
        if "MP3" in q:
            opts['postprocessors'] = [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}]
        self._status("Baixando…", TEXTO)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            self._status("Baixado. O arquivo está na pasta Downloads.", MENTA)
        except Exception as e:
            self._falha("O download falhou", "Confira o link e a sua conexão e tente de novo.", e)
        finally:
            self.root.after(0, self._done)

    def hook(self, d):
        if d['status'] != 'downloading':
            return
        total = d.get('total_bytes') or d.get('total_bytes_estimate')
        if not total:
            return
        p = min(d.get('downloaded_bytes', 0) / total, 1)
        eta = d.get('eta')
        resta = f", faltam {int(eta)} s" if eta else ""
        self.root.after(0, lambda: self.prog.set(p))
        self._status(f"Baixando… {p:.0%}{resta}", TEXTO)

    # --- PÁGINAS DE CONVERSÃO ---
    def setup_converter(self, pagina, texto_escolher, escolher, formatos, converter, dica):
        """Monta a faixa 'formato de origem → formato de destino'."""
        faixa = ctk.CTkFrame(pagina, fg_color=SUPERFICIE, corner_radius=12)
        faixa.grid(row=1, column=0, sticky="ew")
        faixa.grid_columnconfigure(2, weight=1)
        origem = ctk.CTkLabel(faixa, text="?", font=titulo(48), text_color=SUAVE, width=150)
        origem.grid(row=0, column=0, padx=(12, 0), pady=26)
        ctk.CTkLabel(faixa, text="→", font=titulo(32), text_color=TURQUESA).grid(row=0, column=1, padx=12)
        formato = seletor(faixa, formatos, formatos[0])
        formato.configure(font=titulo(20), height=52, fg_color=FUNDO, unselected_color=FUNDO)
        formato.grid(row=0, column=2, padx=(12, 24), sticky="ew")

        linha = ctk.CTkFrame(pagina, fg_color="transparent")
        linha.grid(row=2, column=0, pady=18, sticky="ew")
        botao(linha, texto_escolher, escolher, width=150).pack(side="left")
        nome = ctk.CTkLabel(linha, text="Nenhum arquivo escolhido", text_color=SUAVE, font=corpo())
        nome.pack(side="left", padx=14)

        btn = botao_principal(pagina, "Converter", converter)
        btn.grid(row=3, column=0, sticky="w")
        ajuda = ctk.CTkLabel(pagina, text=dica, text_color=SUAVE, font=corpo(13))
        ajuda.grid(row=4, column=0, pady=(10, 0), sticky="w")
        return formato, btn, nome, origem, ajuda

    def _escolhido(self, path, origem, nome):
        origem.configure(text=Path(path).suffix.lstrip(".").upper()[:5] or "?", text_color=TEXTO)
        base = os.path.basename(path)
        nome.configure(text=base if len(base) <= 55 else base[:40] + "…" + base[-12:], text_color=TEXTO)
        self.atualizar_botoes()

    def sel_v(self):
        path = filedialog.askopenfilename(filetypes=[
            ("Áudio e vídeo", "*.mp4 *.mkv *.mov *.avi *.webm *.mp3 *.wav *.m4a *.flac *.ogg"), ("Todos", "*.*")])
        if path:
            self.path_v = path
            self._escolhido(path, self.origem_v, self.lbl_v)

    def conv_v(self):
        if self.path_v:
            self._start(self._thread_conv_v)

    def _thread_conv_v(self):
        fmt = self.v_fmt.get().lower()
        ext_origem = Path(self.path_v).suffix.lower()
        out = os.path.join(self.pasta_downloads, Path(self.path_v).stem + f"_convertido.{fmt}")
        self._status(f"Convertendo para {fmt.upper()}…", TEXTO)
        self.root.after(0, lambda: (self.prog.configure(mode="indeterminate"), self.prog.start()))
        try:
            # Caso especial: MP3 para MP4 (Cria tela preta)
            if fmt == "mp4" and ext_origem == ".mp3":
                audio = AudioFileClip(self.path_v)
                black_clip = ColorClip(size=(1280, 720), color=(0, 0, 0), duration=audio.duration)
                black_clip = black_clip.with_audio(audio)
                black_clip.write_videofile(out, fps=24, logger=None, codec="libx264")
                audio.close()
                black_clip.close()
            elif fmt == "mp3":
                audio = AudioFileClip(self.path_v)
                audio.write_audiofile(out, logger=None)
                audio.close()
            else:
                clip = VideoFileClip(self.path_v)
                clip.write_videofile(out, codec="libx264", audio_codec="aac", logger=None)
                clip.close()
            self._status(f"Convertido: {os.path.basename(out)}", MENTA)
        except Exception as e:
            self._falha("A conversão falhou", "Confira se o arquivo abre em um player e se tem áudio ou vídeo.", e)
        finally:
            self.root.after(0, self._done)

    def sel_i(self):
        path = filedialog.askopenfilename(filetypes=[
            ("Imagens", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff *.ico"), ("Todos", "*.*")])
        if not path:
            return
        try:
            with Image.open(path) as img:
                img.thumbnail((400, 360))
                previa = img.copy()
        except Exception as e:
            self._falha("Não foi possível abrir a imagem", "Escolha um arquivo PNG, JPG ou WEBP.", e)
            return
        self.path_i = path
        escala = min(1, 200 / previa.width, 130 / previa.height)
        self.lbl_preview.configure(image=ctk.CTkImage(
            previa, size=(max(1, int(previa.width * escala)), max(1, int(previa.height * escala)))))
        self._escolhido(path, self.origem_i, self.lbl_i)

    def conv_i(self):
        if self.path_i:
            self._start(self._thread_conv_i)

    def _thread_conv_i(self):
        self._status("Convertendo…", TEXTO)
        try:
            img = Image.open(self.path_i)
            fmt = self.i_fmt.get().lower()
            out = os.path.join(self.pasta_downloads, Path(self.path_i).stem + f"_processada.{fmt}")
            if self.i_fmt.get() == "JPG":
                img = img.convert("RGB")
            img.save(out)
            self._status(f"Convertido: {os.path.basename(out)}", MENTA)
        except Exception as e:
            self._falha("A conversão falhou", "Confira se a imagem não está corrompida e tente outro formato.", e)
        finally:
            self.root.after(0, self._done)

    def open_f(self):
        try:
            os.startfile(self.pasta_downloads)
        except OSError as e:
            self._falha("Não foi possível abrir a pasta", "Abra a pasta Downloads pelo Explorador de Arquivos.", e)


if __name__ == "__main__":
    app_root = ctk.CTk()
    ShiftMeltUltra(app_root)
    app_root.mainloop()
