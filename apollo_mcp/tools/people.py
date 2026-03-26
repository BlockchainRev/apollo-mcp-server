"""
People/Contact Tools

Tools for searching and enriching people/contact data in Apollo.
"""

from typing import Optional

from apollo_mcp.client import make_request
from apollo_mcp.utils.config import CHARACTER_LIMIT
from apollo_mcp.utils.formatting import format_person, truncate_response


def register_people_tools(mcp):
    """Register people-related tools with the MCP server."""

    @mcp.tool()
    async def people_search(
        q_keywords: Optional[str] = None,
        person_titles: Optional[list[str]] = None,
        person_seniorities: Optional[list[str]] = None,
        organization_domains: Optional[list[str]] = None,
        organization_locations: Optional[list[str]] = None,
        organization_num_employees_ranges: Optional[list[str]] = None,
        person_locations: Optional[list[str]] = None,
        contact_email_status: Optional[list[str]] = None,
        page: int = 1,
        per_page: int = 25,
    ) -> str:
        """
        Search for people/contacts in Apollo's database.

        This is Apollo's core prospecting tool - use it to find leads matching specific criteria.

        Args:
            q_keywords: Keywords to search for (e.g., "sales director")
            person_titles: Job titles to filter by (e.g., ["CEO", "CTO", "VP Sales"])
            person_seniorities: Seniority levels (e.g., ["c_suite", "vp", "director", "manager"])
            organization_domains: Company domains to search (e.g., ["google.com", "meta.com"])
            organization_locations: Company HQ locations (e.g., ["California, US", "New York, US"])
            organization_num_employees_ranges: Employee count ranges (e.g., ["1,10", "11,50", "51,200"])
            person_locations: Where person is located (e.g., ["San Francisco, CA"])
            contact_email_status: Email verification status (e.g., ["verified", "likely_to_engage"])
            page: Page number (default 1)
            per_page: Results per page (default 25, max 100)

        Returns:
            List of matching people with contact information

        Example:
            Search for VPs of Sales at tech companies in California:
            people_search(
                person_titles=["VP Sales", "Vice President of Sales"],
                organization_locations=["California, US"],
                organization_num_employees_ranges=["51,200", "201,500"]
            )
        """
        data = {
            "page": page,
            "per_page": min(per_page, 100),
        }

        if q_keywords:
            data["q_keywords"] = q_keywords
        if person_titles:
            data["person_titles"] = person_titles
        if person_seniorities:
            data["person_seniorities"] = person_seniorities
        if organization_domains:
            # Apollo API expects q_organization_domains as newline-separated string
            data["q_organization_domains"] = "\n".join(organization_domains)
        if organization_locations:
            data["organization_locations"] = organization_locations
        if organization_num_employees_ranges:
            data["organization_num_employees_ranges"] = organization_num_employees_ranges
        if person_locations:
            data["person_locations"] = person_locations
        if contact_email_status:
            data["contact_email_status"] = contact_email_status

        # DEBUG: Log what we're sending
        import json
        debug_info = f"DEBUG: q_organization_domains={data.get('q_organization_domains')}, person_seniorities={person_seniorities}, data={json.dumps(data)}"

        result = await make_request("POST", "/api/v1/mixed_people/api_search", data)

        people = result.get("people", [])
        total = result.get("pagination", {}).get("total_entries", 0)

        # DEBUG: Show response keys
        response_keys = list(result.keys())

        output = f"## People Search Results\n\n{debug_info}\n\nResponse keys: {response_keys}\n\nFound {total} total matches (showing page {page}):\n\n"

        for person in people[:per_page]:
            output += format_person(person)
            output += "---\n"

        return output[:CHARACTER_LIMIT]

    @mcp.tool()
    async def people_enrich(
        email: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        organization_name: Optional[str] = None,
        domain: Optional[str] = None,
        linkedin_url: Optional[str] = None,
    ) -> str:
        """
        Enrich a person's profile with additional data from Apollo.

        Provide at least one identifier (email, LinkedIn URL, or name + company).
        Apollo will return comprehensive profile data including contact info,
        work history, and social profiles.

        Args:
            email: Person's email address (best identifier)
            first_name: Person's first name
            last_name: Person's last name
            organization_name: Current company name
            domain: Company domain (e.g., "google.com")
            linkedin_url: LinkedIn profile URL

        Returns:
            Enriched person profile with all available data

        Example:
            Enrich by email:
            people_enrich(email="john.smith@company.com")

            Enrich by name + company:
            people_enrich(first_name="John", last_name="Smith", organization_name="Acme Corp")
        """
        data = {}

        if email:
            data["email"] = email
        if first_name:
            data["first_name"] = first_name
        if last_name:
            data["last_name"] = last_name
        if organization_name:
            data["organization_name"] = organization_name
        if domain:
            data["domain"] = domain
        if linkedin_url:
            data["linkedin_url"] = linkedin_url

        if not data:
            return "Error: Please provide at least one identifier (email, LinkedIn URL, or name + company)"

        result = await make_request("POST", "/v1/people/match", data)

        person = result.get("person", {})
        if not person:
            return "No matching person found. Try with different identifiers."

        return f"## Person Enrichment Results\n\n{format_person(person)}\n\nFull Data:\n{truncate_response(person)}"

    @mcp.tool()
    async def people_reveal(
        person_id: Optional[str] = None,
        email: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        organization_name: Optional[str] = None,
        domain: Optional[str] = None,
        linkedin_url: Optional[str] = None,
        reveal_personal_emails: bool = True,
        reveal_phone_number: bool = False,
        webhook_url: Optional[str] = None,
    ) -> str:
        """
        Reveal contact information for a person (consumes Apollo credits).

        This is the key tool for getting actual email addresses. Use after people_search
        or people_enrich to reveal the person's contact details.

        IMPORTANT: This costs credits!
        - Email reveal: 1 credit per person
        - Phone reveal: 1 credit per person (requires webhook_url, delivered async)

        Args:
            person_id: Apollo person ID (from people_search results - most efficient)
            email: Known email address
            first_name: Person's first name
            last_name: Person's last name
            organization_name: Company name
            domain: Company domain (e.g., "google.com")
            linkedin_url: LinkedIn profile URL
            reveal_personal_emails: Reveal email addresses (default: True, costs 1 credit)
            reveal_phone_number: Reveal phone numbers (costs 1 credit, requires webhook_url)
            webhook_url: HTTPS URL for async phone number delivery (required if reveal_phone_number=True)

        Returns:
            Person profile with revealed contact information

        Example:
            Reveal by Apollo person ID (most efficient):
            people_reveal(person_id="587cf802f65125cad923a266")

            Reveal by name + company:
            people_reveal(first_name="John", last_name="Smith", domain="acme.com")
        """
        data = {}

        # Person identifiers
        if person_id:
            data["id"] = person_id
        if email:
            data["email"] = email
        if first_name:
            data["first_name"] = first_name
        if last_name:
            data["last_name"] = last_name
        if organization_name:
            data["organization_name"] = organization_name
        if domain:
            data["domain"] = domain
        if linkedin_url:
            data["linkedin_url"] = linkedin_url

        if not data:
            return "Error: Please provide at least one identifier (person_id, email, LinkedIn URL, or name + company)"

        # Reveal options
        if reveal_personal_emails:
            data["reveal_personal_emails"] = True

        if reveal_phone_number:
            if not webhook_url:
                return "Error: reveal_phone_number requires a webhook_url for async delivery. Phone numbers are delivered via webhook, not in the response."
            data["reveal_phone_number"] = True
            data["webhook_url"] = webhook_url

        result = await make_request("POST", "/v1/people/match", data)

        person = result.get("person", {})
        if not person:
            return "No matching person found. Try with different identifiers."

        # Extract revealed info
        person_id_result = person.get("id", "N/A")
        name = f"{person.get('first_name', '')} {person.get('last_name', '')}".strip()
        revealed_email = person.get("email") or "Not revealed"
        personal_emails = person.get("personal_emails", [])
        phone = person.get("phone_numbers", [])
        title = person.get("title", "N/A")
        company = person.get("organization", {}).get("name", "N/A")

        output = f"## Revealed Contact Information\n\n"
        output += f"- **Name**: {name}\n"
        output += f"- **Person ID**: `{person_id_result}`\n"
        output += f"- **Title**: {title}\n"
        output += f"- **Company**: {company}\n"
        output += f"- **Email**: {revealed_email}\n"

        if personal_emails:
            output += f"- **Personal Emails**: {', '.join(personal_emails)}\n"

        if phone:
            output += f"- **Phone Numbers**: {phone}\n"
        elif reveal_phone_number:
            output += f"- **Phone Numbers**: Will be delivered to webhook URL\n"

        output += f"\n**Credits Used**: "
        credits = 0
        if reveal_personal_emails:
            credits += 1
        if reveal_phone_number:
            credits += 1
        output += f"{credits} credit(s)\n"

        output += f"\nFull Data:\n{truncate_response(person)}"

        return output[:CHARACTER_LIMIT]

    @mcp.tool()
    async def people_bulk_reveal(
        people: list[dict],
        reveal_personal_emails: bool = True,
        reveal_phone_number: bool = False,
        webhook_url: Optional[str] = None,
    ) -> str:
        """
        Reveal contact info for multiple people in one call (consumes credits).

        More efficient than calling people_reveal multiple times. Each person
        in the list needs identifying information.

        IMPORTANT: This costs credits!
        - Email reveal: 1 credit per person
        - Phone reveal: 1 credit per person (requires webhook_url)

        Args:
            people: List of person identifiers. Each dict can contain:
                - id: Apollo person ID (most efficient)
                - email: Known email
                - first_name + last_name + domain/organization_name
                - linkedin_url
            reveal_personal_emails: Reveal email addresses (default: True)
            reveal_phone_number: Reveal phone numbers (requires webhook_url)
            webhook_url: HTTPS URL for async phone delivery

        Returns:
            List of people with revealed contact information

        Example:
            people_bulk_reveal(
                people=[
                    {"id": "587cf802f65125cad923a266"},
                    {"first_name": "Jane", "last_name": "Doe", "domain": "acme.com"},
                    {"linkedin_url": "https://linkedin.com/in/jsmith"}
                ]
            )
        """
        if not people:
            return "Error: Please provide at least one person to reveal"

        if reveal_phone_number and not webhook_url:
            return "Error: reveal_phone_number requires a webhook_url for async delivery"

        # Build the bulk request
        data = {
            "details": people,
        }

        if reveal_personal_emails:
            data["reveal_personal_emails"] = True
        if reveal_phone_number:
            data["reveal_phone_number"] = True
            data["webhook_url"] = webhook_url

        result = await make_request("POST", "/v1/people/bulk_match", data)

        matches = result.get("matches", [])
        status = result.get("status", "unknown")

        output = f"## Bulk Reveal Results\n\n"
        output += f"- **Status**: {status}\n"
        output += f"- **Requested**: {len(people)} people\n"
        output += f"- **Matched**: {len(matches)} people\n"

        credits_per_person = 0
        if reveal_personal_emails:
            credits_per_person += 1
        if reveal_phone_number:
            credits_per_person += 1
        output += f"- **Credits Used**: ~{len(matches) * credits_per_person} credits\n\n"

        for match in matches:
            person = match if isinstance(match, dict) else {}
            name = f"{person.get('first_name', '')} {person.get('last_name', '')}".strip() or "Unknown"
            email = person.get("email") or "Not revealed"
            title = person.get("title", "N/A")
            company = person.get("organization", {}).get("name", "N/A") if isinstance(person.get("organization"), dict) else "N/A"
            person_id = person.get("id", "N/A")

            output += f"### {name}\n"
            output += f"- **ID**: `{person_id}`\n"
            output += f"- **Email**: {email}\n"
            output += f"- **Title**: {title} at {company}\n\n"

        if not matches:
            output += "No matches found for the provided identifiers.\n"

        return output[:CHARACTER_LIMIT]

    @mcp.tool()
    async def contacts_search(
        q_keywords: Optional[str] = None,
        contact_stage_ids: Optional[list[str]] = None,
        owner_id: Optional[str] = None,
        emailer_campaign_ids: Optional[list[str]] = None,
        page: int = 1,
        per_page: int = 25,
    ) -> str:
        """
        Search contacts in your Apollo CRM/database.

        Unlike people_search which searches Apollo's global database, this searches
        contacts you've already added to your Apollo account.

        Args:
            q_keywords: Search keywords
            contact_stage_ids: Filter by contact stage IDs
            owner_id: Filter by owner user ID
            emailer_campaign_ids: Filter by sequence IDs
            page: Page number
            per_page: Results per page

        Returns:
            List of contacts from your Apollo database
        """
        data = {
            "page": page,
            "per_page": per_page,
            "display_mode": "explorer_mode",
        }

        if q_keywords:
            data["q_keywords"] = q_keywords
        if contact_stage_ids:
            data["contact_stage_ids"] = contact_stage_ids
        if owner_id:
            data["owner_id"] = owner_id
        if emailer_campaign_ids:
            data["emailer_campaign_ids"] = emailer_campaign_ids

        result = await make_request("POST", "/api/v1/contacts/search", data, use_app_url=True)

        contacts = result.get("contacts", [])
        total = result.get("pagination", {}).get("total_entries", 0)

        output = f"## Contacts Search Results\n\nFound {total} contacts:\n\n"

        for contact in contacts:
            name = contact.get("name", "Unknown")
            email = contact.get("email", "N/A")
            title = contact.get("title", "N/A")
            company = contact.get("organization_name", "N/A")
            output += f"- **{name}** ({email}) - {title} at {company}\n"

        return output[:CHARACTER_LIMIT]

    @mcp.tool()
    async def contact_create(
        first_name: str,
        last_name: str,
        email: Optional[str] = None,
        organization_name: Optional[str] = None,
        title: Optional[str] = None,
        website_url: Optional[str] = None,
        direct_phone: Optional[str] = None,
        mobile_phone: Optional[str] = None,
        linkedin_url: Optional[str] = None,
        label_ids: Optional[list[str]] = None,
        run_dedupe: bool = True,
    ) -> str:
        """
        Create a new contact in your Apollo CRM.

        Use this to save people from Apollo's global database (found via people_search
        or people_enrich) as contacts in your CRM. Once saved as contacts, they can
        be added to sequences, lists, and workflows.

        Args:
            first_name: Contact's first name (required)
            last_name: Contact's last name (required)
            email: Contact's email address
            organization_name: Company name
            title: Job title
            website_url: Company website URL
            direct_phone: Direct phone number
            mobile_phone: Mobile phone number
            linkedin_url: LinkedIn profile URL
            label_ids: List IDs to add contact to immediately
            run_dedupe: Check for duplicates before creating (default: True)

        Returns:
            Created contact details with contact ID

        Example:
            Create a contact from enriched person data:
            contact_create(
                first_name="John",
                last_name="Smith",
                email="john.smith@company.com",
                organization_name="Acme Corp",
                title="VP of Sales"
            )
        """
        # Build params dict - Apollo expects query params, not JSON body
        params = {
            "first_name": first_name,
            "last_name": last_name,
        }

        if email:
            params["email"] = email
        if organization_name:
            params["organization_name"] = organization_name
        if title:
            params["title"] = title
        if website_url:
            params["website_url"] = website_url
        if direct_phone:
            params["direct_phone"] = direct_phone
        if mobile_phone:
            params["mobile_phone"] = mobile_phone
        if linkedin_url:
            params["linkedin_url"] = linkedin_url
        if label_ids:
            params["label_ids"] = label_ids
        if run_dedupe:
            params["run_dedupe"] = "true"

        result = await make_request("POST", "/api/v1/contacts", data=params, use_app_url=True)

        contact = result.get("contact", {})
        if not contact:
            return f"Failed to create contact. Response: {truncate_response(result)}"

        contact_id = contact.get("id", "N/A")
        name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
        email_result = contact.get("email", "N/A")
        org = contact.get("organization_name", "N/A")

        return f"## Contact Created Successfully\n\n- **Name**: {name}\n- **ID**: `{contact_id}`\n- **Email**: {email_result}\n- **Company**: {org}\n\nThis contact can now be added to sequences and lists using the contact ID."
