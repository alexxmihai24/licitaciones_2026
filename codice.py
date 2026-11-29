"""Parser de los feeds ATOM/CODICE de la Plataforma de Contratación del Sector Público (PLACSP)."""
import xml.etree.ElementTree as ET

ATOM = "{http://www.w3.org/2005/Atom}"
TOMBSTONE = "{http://purl.org/atompub/tombstones/1.0}deleted-entry"
TIPOS_DOC = (("LegalDocumentReference", "PCAP"), ("TechnicalDocumentReference", "PPT"),
             ("AdditionalDocumentReference", "OTRO"))


def _txt(el, path):
    x = el.find(path) if el is not None else None
    return x.text.strip() if x is not None and x.text and x.text.strip() else None


def _num(el, path):
    t = _txt(el, path)
    return float(t) if t else None


def _cpvs(pp):
    if pp is None:
        return []
    return [c.text.strip() for c in pp.findall("{*}RequiredCommodityClassification/{*}ItemClassificationCode") if c.text]


def _duracion(pp):
    per = pp.find("{*}PlannedPeriod") if pp is not None else None
    if per is None:
        return None
    dm = per.find("{*}DurationMeasure")
    if dm is not None and dm.text:
        return f"{dm.text.strip()} {dm.get('unitCode', '')}".strip()
    ini, fin = _txt(per, "{*}StartDate"), _txt(per, "{*}EndDate")
    return f"{ini or '?'} → {fin or '?'}" if ini or fin else None


def _docs(cfs):
    docs = []
    for tag, tipo in TIPOS_DOC:
        for ref in cfs.findall("{*}" + tag):
            docs.append({"tipo": tipo, "nombre": _txt(ref, "{*}ID"),
                         "url": _txt(ref, "{*}Attachment/{*}ExternalReference/{*}URI")})
    # ponytail: algunos órganos cuelgan los pliegos como GeneralDocument; van como OTRO al final
    for ref in cfs.findall("{*}GeneralDocument/{*}GeneralDocumentDocumentReference"):
        ext = ref.find("{*}Attachment/{*}ExternalReference")
        docs.append({"tipo": "OTRO", "nombre": _txt(ext, "{*}FileName") or _txt(ref, "{*}ID"),
                     "url": _txt(ext, "{*}URI")})
    return docs


def _anuncios(cfs):
    out = []
    for v in cfs.findall("{*}ValidNoticeInfo"):
        tipo = _txt(v, "{*}NoticeTypeCode")
        for st in v.findall("{*}AdditionalPublicationStatus"):
            medio = _txt(st, "{*}PublicationMediaName")
            for ref in st.findall("{*}AdditionalPublicationDocumentReference"):
                out.append({"tipo": tipo, "medio": medio, "fecha": _txt(ref, "{*}IssueDate")})
    return out


def parse_entry(entry, fuente):
    cfs = entry.find("{*}ContractFolderStatus")
    if cfs is None:
        return None
    pp = cfs.find("{*}ProcurementProject")
    tp = cfs.find("{*}TenderingProcess")
    lotes = []
    for lot in cfs.findall("{*}ProcurementProjectLot"):
        lp = lot.find("{*}ProcurementProject")
        lotes.append({"id": _txt(lot, "{*}ID"), "titulo": _txt(lp, "{*}Name"),
                      "importe_sin_iva": _num(lp, "{*}BudgetAmount/{*}TaxExclusiveAmount"), "cpv": _cpvs(lp)})
    fecha_cierre = _txt(tp, "{*}TenderSubmissionDeadlinePeriod/{*}EndDate")
    hora_cierre = _txt(tp, "{*}TenderSubmissionDeadlinePeriod/{*}EndTime")
    link = entry.find(ATOM + "link")
    return {
        "id": _txt(entry, ATOM + "id"),
        "updated": _txt(entry, ATOM + "updated"),
        "enlace": link.get("href") if link is not None else None,
        "fuente": fuente,
        "expediente": _txt(cfs, "{*}ContractFolderID"),
        "estado": _txt(cfs, "{*}ContractFolderStatusCode"),
        "titulo": _txt(pp, "{*}Name") or _txt(entry, ATOM + "title"),
        "organo": _txt(cfs, "{*}LocatedContractingParty/{*}Party/{*}PartyName/{*}Name"),
        "tipo_contrato": _txt(pp, "{*}TypeCode"),
        "procedimiento": _txt(tp, "{*}ProcedureCode"),
        "cpv": list(dict.fromkeys(_cpvs(pp) + [c for lo in lotes for c in lo["cpv"]])),
        "importe_sin_iva": _num(pp, "{*}BudgetAmount/{*}TaxExclusiveAmount"),
        "importe_con_iva": _num(pp, "{*}BudgetAmount/{*}TotalAmount"),
        "valor_estimado": _num(pp, "{*}BudgetAmount/{*}EstimatedOverallContractAmount"),
        "lotes": lotes,
        "duracion": _duracion(pp),
        "prorroga": _txt(pp, "{*}ContractExtension/{*}OptionsDescription")
                    or _txt(pp, "{*}ContractExtension/{*}OptionValidityPeriod/{*}Description"),
        "cierre": f"{fecha_cierre} {hora_cierre[:5]}" if fecha_cierre and hora_cierre else fecha_cierre,
        "criterios": [{"descripcion": _txt(c, "{*}Description"), "peso": _num(c, "{*}WeightNumeric"),
                       "tipo": _txt(c, "{*}AwardingCriteriaTypeCode")}
                      for c in cfs.findall("{*}TenderingTerms/{*}AwardingTerms/{*}AwardingCriteria")],
        "docs": _docs(cfs),
        "anuncios": _anuncios(cfs),
    }


def leer_pagina(xml, fuente):
    """Devuelve (licitaciones, borrados, url_siguiente) de una página del feed."""
    root = ET.fromstring(xml)
    lics = [l for e in root.findall(ATOM + "entry") if (l := parse_entry(e, fuente))]
    borrados = [{"id": b.get("ref"), "cuando": b.get("when")} for b in root.findall(TOMBSTONE)]
    sig = next((l.get("href") for l in root.findall(ATOM + "link") if l.get("rel") == "next"), None)
    return lics, borrados, sig
