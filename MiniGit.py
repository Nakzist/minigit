import argparse
import sys
import os
from GitCommands import (
    cmd_init, cmd_cat_file, cmd_hash_object, cmd_ls_tree, cmd_checkout,
    cmd_show_ref, cmd_tag, cmd_rev_parse, cmd_log,
    cmd_add, cmd_rm, cmd_ls_files, cmd_status, cmd_commit
)

def build_parser():
    parser = argparse.ArgumentParser(description="MiniGit Sürüm Kontrol Sistemi")
    subparsers = parser.add_subparsers(title="Alt Komutlar", dest="command", required=True)

    # init
    init_parser = subparsers.add_parser("init", help="Yeni ve boş bir MiniGit deposu oluştur")
    init_parser.add_argument("path", metavar="DIRECTORY", nargs="?", default=".", help="Deponun oluşturulacağı dizin")
    init_parser.set_defaults(func=cmd_init)

    # cat-file
    cat_parser = subparsers.add_parser("cat-file", help="Nesne içeriğini sağla")
    cat_parser.add_argument("type", metavar="TYPE", choices=["blob", "commit", "tag", "tree"], help="Nesne tipi")
    cat_parser.add_argument("object", metavar="OBJECT", help="Görüntülenecek nesne (SHA-1)")
    cat_parser.set_defaults(func=cmd_cat_file)

    # hash-object
    hash_parser = subparsers.add_parser("hash-object", help="Nesneyi hesapla ve isteğe bağlı olarak depoya yaz")
    hash_parser.add_argument("-t", metavar="TYPE", dest="type", choices=["blob", "commit", "tag", "tree"], default="blob", help="Nesne tipi")
    hash_parser.add_argument("-w", dest="write", action="store_true", help="Nesneyi veritabanına yaz")
    hash_parser.add_argument("path", metavar="FILE", help="Hash'lenecek dosya")
    hash_parser.set_defaults(func=cmd_hash_object)

    # ls-tree
    ls_parser = subparsers.add_parser("ls-tree", help="Bir tree nesnesinin içeriğini listele")
    ls_parser.add_argument("object", metavar="OBJECT", help="Listelenecek tree nesnesi")
    ls_parser.set_defaults(func=cmd_ls_tree)

    # checkout
    checkout_parser = subparsers.add_parser("checkout", help="Bir commit veya tree'yi çalışma dizinine çıkart")
    checkout_parser.add_argument("commit", metavar="COMMIT-OR-TREE", help="Çıkartılacak commit veya tree")
    checkout_parser.add_argument("path", metavar="DIRECTORY", help="Hedef dizin")
    checkout_parser.set_defaults(func=cmd_checkout)

    # show-ref
    show_ref_parser = subparsers.add_parser("show-ref", help="Depodaki referansları listele")
    show_ref_parser.set_defaults(func=cmd_show_ref)

    # tag
    tag_parser = subparsers.add_parser("tag", help="Etiket listele veya oluştur")
    tag_parser.add_argument("-a", dest="annotated", action="store_true", help="Açıklamalı (annotated) etiket oluştur")
    tag_parser.add_argument("name", metavar="NAME", nargs="?", help="Etiket adı")
    tag_parser.add_argument("object", metavar="OBJECT", nargs="?", default="HEAD", help="Etiketlenecek nesne")
    tag_parser.set_defaults(func=cmd_tag)

    # rev-parse
    rev_parser = subparsers.add_parser("rev-parse", help="Bir revizyonu nesne ID'sine çöz")
    rev_parser.add_argument("--type", metavar="TYPE", dest="type", choices=["blob", "commit", "tag", "tree"], help="Nesne tipini filtrele")
    rev_parser.add_argument("name", metavar="NAME", help="Çözülecek revizyon adı")
    rev_parser.set_defaults(func=cmd_rev_parse)

    # log
    log_parser = subparsers.add_parser("log", help="Commit geçmişini (DAG) görselleştir")
    log_parser.add_argument("commit", metavar="COMMIT", nargs="?", default="HEAD", help="Başlangıç commit'i")
    log_parser.set_defaults(func=cmd_log)

    # add
    add_parser = subparsers.add_parser("add", help="Dosyaları evreleme alanına (index) ekle")
    add_parser.add_argument("path", metavar="FILE", help="Eklenecek dosya")
    add_parser.set_defaults(func=cmd_add)

    # rm
    rm_parser = subparsers.add_parser("rm", help="Dosyaları index'ten kaldır")
    rm_parser.add_argument("path", metavar="FILE", help="Kaldırılacak dosya")
    rm_parser.set_defaults(func=cmd_rm)

    # ls-files
    ls_files_parser = subparsers.add_parser("ls-files", help="İndex'teki dosyaları listele")
    ls_files_parser.set_defaults(func=cmd_ls_files)

    # status
    status_parser = subparsers.add_parser("status", help="Çalışma dizini durumunu göster")
    status_parser.set_defaults(func=cmd_status)

    # commit
    commit_parser = subparsers.add_parser("commit", help="Değişiklikleri kaydet (commit et)")
    commit_parser.add_argument("-m", metavar="MESSAGE", dest="message", required=True, help="Commit mesajı")
    commit_parser.set_defaults(func=cmd_commit)

    return parser

def main(argv=sys.argv[1:]):
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "func"):
        try:
            args.func(args)
        except Exception as e:
            print(f"fatal: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()




