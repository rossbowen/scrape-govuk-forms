import json
import logging
import time

import pandas as pd
import requests
from bs4 import BeautifulSoup, Tag

# Set a custom User-Agent for all requests
HEADERS = {"User-Agent": "scrape-govuk-forms/1.0 (contact: your-email@example.com)"}

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")


req = requests.get(
    "https://www.gov.uk/api/content/government/collections/forms-for-company-registration-and-filing",
    headers=HEADERS,
)

if req.status_code == 200:
    base_data = req.json()
    collections = base_data.get("links", {}).get("documents", [])

    output = []

    for collection in collections:
        collection_url = collection.get("api_url").replace(
            "https://www.gov.uk/api/content/",
            "https://www.gov.uk/",
        )

        logging.info(f"Fetching collection page: {collection_url}")
        response = requests.get(collection_url, headers=HEADERS)
        time.sleep(0.1)  # Be polite to the server
        soup = BeautifulSoup(response.text, "html.parser")

        collection_name = soup.find("h1").get_text(strip=True)
        logging.info(f"Collection name: {collection_name}")
        target_h3s = soup.find_all("h3", class_="govuk-heading-m govuk-!-font-size-27")
        logging.info(f"Found {len(target_h3s)} sections (h3s)")

        for h3 in target_h3s:
            section_name = h3.get_text(strip=True)
            logging.info(f"Processing section: {section_name}")

            for sibling in h3.find_next_siblings():
                if sibling.name == "h3" and set(
                    ["govuk-heading-m", "govuk-!-font-size-27"]
                ).issubset(sibling.get("class", [])):
                    break

                if isinstance(sibling, Tag):
                    for link in sibling.find_all(
                        "a",
                        href=True,
                        class_="govuk-link gem-c-force-print-link-styles",
                    ):
                        form_landing_page_url = link.get("href")
                        if form_landing_page_url.startswith("/"):
                            form_landing_page_url = (
                                "https://www.gov.uk" + form_landing_page_url
                            )

                        api_url = form_landing_page_url.replace(
                            "https://www.gov.uk/",
                            "https://www.gov.uk/api/content/",
                        )
                        logging.info(f"Fetching API data for: {form_landing_page_url}")
                        api_response = requests.get(api_url, headers=HEADERS)
                        time.sleep(0.1)  # Be polite to the server
                        api_response.raise_for_status()
                        api_data = api_response.json()

                        # Extract pdf attachments if present
                        attachments = api_data.get("details", {}).get("attachments", [])
                        logging.info(f"Found {len(attachments)} attachments on page")
                        is_first = True
                        for att in attachments:
                            if att.get("content_type") == "application/pdf":
                                logging.info(
                                    f"Adding PDF: {att.get('title')} ({att.get('url')})"
                                )
                                output.append(
                                    {
                                        "collection": collection_name,
                                        "section": section_name,
                                        "form_landing_page_url": form_landing_page_url,
                                        "pdf_title": att.get("title"),
                                        "locale": att.get("locale"),
                                        "description": api_data.get("description"),
                                        "pdf_url": att.get("url"),
                                        "pdf_file_size": att.get("file_size"),
                                        "pdf_number_of_pages": att.get(
                                            "number_of_pages"
                                        ),
                                        "pdf_id": att.get("id"),
                                        "pdf_accessible": att.get("accessible", False),
                                        "is_first_attachment": is_first,
                                    }
                                )
                                is_first = False

    # Save as CSV using pandas
    logging.info(f"Saving {len(output)} entries to forms.csv")
    df = pd.DataFrame(output)
    df.to_csv("forms.csv", index=False)
    logging.info("Done.")
