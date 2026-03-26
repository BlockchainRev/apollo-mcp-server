"""
Tests for people tools including people_reveal and people_bulk_reveal.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock


class MockMCP:
    """Mock MCP server that captures registered tools."""

    def __init__(self):
        self.tools = {}

    def tool(self):
        """Decorator that captures the tool function."""
        def decorator(func):
            self.tools[func.__name__] = func
            return func
        return decorator


@pytest.fixture
def mock_mcp():
    """Create a mock MCP and register people tools."""
    from apollo_mcp.tools.people import register_people_tools

    mcp = MockMCP()
    register_people_tools(mcp)
    return mcp


# =============================================================================
# people_reveal tests
# =============================================================================

class TestPeopleReveal:
    """Tests for the people_reveal tool."""

    @pytest.mark.asyncio
    async def test_reveal_by_person_id(self, mock_mcp):
        """Test revealing contact info by Apollo person ID."""
        mock_response = {
            "person": {
                "id": "587cf802f65125cad923a266",
                "first_name": "John",
                "last_name": "Smith",
                "email": "john.smith@acme.com",
                "title": "VP of Sales",
                "organization": {"name": "Acme Corp"},
                "personal_emails": ["john.personal@gmail.com"],
            }
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["people_reveal"](
                person_id="587cf802f65125cad923a266"
            )

            # Verify API was called correctly
            mock_request.assert_called_once()
            call_args = mock_request.call_args
            assert call_args.args[0] == "POST"
            assert call_args.args[1] == "/v1/people/match"
            data = call_args.args[2]
            assert data["id"] == "587cf802f65125cad923a266"
            assert data["reveal_personal_emails"] is True

            # Verify output contains revealed info
            assert "John Smith" in result
            assert "john.smith@acme.com" in result
            assert "VP of Sales" in result
            assert "Acme Corp" in result
            assert "john.personal@gmail.com" in result

    @pytest.mark.asyncio
    async def test_reveal_by_name_and_domain(self, mock_mcp):
        """Test revealing contact info by name + domain."""
        mock_response = {
            "person": {
                "id": "abc123",
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane.doe@company.com",
                "title": "CTO",
                "organization": {"name": "Company Inc"},
            }
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["people_reveal"](
                first_name="Jane",
                last_name="Doe",
                domain="company.com"
            )

            # Verify API was called with correct data
            call_args = mock_request.call_args
            data = call_args.args[2]
            assert data["first_name"] == "Jane"
            assert data["last_name"] == "Doe"
            assert data["domain"] == "company.com"

            # Verify output
            assert "Jane Doe" in result
            assert "jane.doe@company.com" in result

    @pytest.mark.asyncio
    async def test_reveal_no_identifier_error(self, mock_mcp):
        """Test that error is returned when no identifier provided."""
        result = await mock_mcp.tools["people_reveal"]()

        assert "Error" in result
        assert "identifier" in result.lower()

    @pytest.mark.asyncio
    async def test_reveal_phone_without_webhook_error(self, mock_mcp):
        """Test that phone reveal requires webhook URL."""
        result = await mock_mcp.tools["people_reveal"](
            person_id="abc123",
            reveal_phone_number=True
        )

        assert "Error" in result
        assert "webhook_url" in result.lower()

    @pytest.mark.asyncio
    async def test_reveal_phone_with_webhook(self, mock_mcp):
        """Test phone reveal with webhook URL."""
        mock_response = {
            "person": {
                "id": "abc123",
                "first_name": "John",
                "last_name": "Smith",
                "email": "john@test.com",
                "title": "CEO",
                "organization": {"name": "Test Co"},
            }
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["people_reveal"](
                person_id="abc123",
                reveal_phone_number=True,
                webhook_url="https://webhook.example.com/receive"
            )

            # Verify API was called with phone reveal params
            call_args = mock_request.call_args
            data = call_args.args[2]
            assert data["reveal_phone_number"] is True
            assert data["webhook_url"] == "https://webhook.example.com/receive"

            # Verify output mentions webhook delivery
            assert "webhook" in result.lower()

    @pytest.mark.asyncio
    async def test_reveal_no_match_found(self, mock_mcp):
        """Test handling when no person is found."""
        mock_response = {"person": {}}

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["people_reveal"](
                first_name="NonExistent",
                last_name="Person",
                domain="nowhere.com"
            )

            assert "No matching person found" in result

    @pytest.mark.asyncio
    async def test_reveal_credits_calculation(self, mock_mcp):
        """Test that credit usage is correctly calculated."""
        mock_response = {
            "person": {
                "id": "abc123",
                "first_name": "Test",
                "last_name": "User",
                "email": "test@test.com",
                "title": "Manager",
                "organization": {"name": "Test"},
            }
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            # Email only = 1 credit
            result = await mock_mcp.tools["people_reveal"](
                person_id="abc123",
                reveal_personal_emails=True,
                reveal_phone_number=False
            )
            assert "1 credit" in result

            # Email + phone = 2 credits
            result = await mock_mcp.tools["people_reveal"](
                person_id="abc123",
                reveal_personal_emails=True,
                reveal_phone_number=True,
                webhook_url="https://hook.example.com"
            )
            assert "2 credit" in result


# =============================================================================
# people_bulk_reveal tests
# =============================================================================

class TestPeopleBulkReveal:
    """Tests for the people_bulk_reveal tool."""

    @pytest.mark.asyncio
    async def test_bulk_reveal_multiple_people(self, mock_mcp):
        """Test bulk reveal with multiple people."""
        mock_response = {
            "status": "success",
            "matches": [
                {
                    "id": "person1",
                    "first_name": "John",
                    "last_name": "Smith",
                    "email": "john@acme.com",
                    "title": "CEO",
                    "organization": {"name": "Acme"},
                },
                {
                    "id": "person2",
                    "first_name": "Jane",
                    "last_name": "Doe",
                    "email": "jane@corp.com",
                    "title": "CTO",
                    "organization": {"name": "Corp Inc"},
                },
            ]
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["people_bulk_reveal"](
                people=[
                    {"id": "person1"},
                    {"first_name": "Jane", "last_name": "Doe", "domain": "corp.com"},
                ]
            )

            # Verify API was called correctly
            mock_request.assert_called_once()
            call_args = mock_request.call_args
            assert call_args.args[0] == "POST"
            assert call_args.args[1] == "/v1/people/bulk_match"
            data = call_args.args[2]
            assert len(data["details"]) == 2

            # Verify output contains both people
            assert "John Smith" in result
            assert "jane@corp.com" in result
            assert "Matched**: 2" in result

    @pytest.mark.asyncio
    async def test_bulk_reveal_empty_list_error(self, mock_mcp):
        """Test that empty people list returns error."""
        result = await mock_mcp.tools["people_bulk_reveal"](people=[])

        assert "Error" in result

    @pytest.mark.asyncio
    async def test_bulk_reveal_phone_without_webhook_error(self, mock_mcp):
        """Test that phone reveal requires webhook URL."""
        result = await mock_mcp.tools["people_bulk_reveal"](
            people=[{"id": "abc123"}],
            reveal_phone_number=True
        )

        assert "Error" in result
        assert "webhook_url" in result.lower()

    @pytest.mark.asyncio
    async def test_bulk_reveal_no_matches(self, mock_mcp):
        """Test handling when no people match."""
        mock_response = {
            "status": "success",
            "matches": []
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["people_bulk_reveal"](
                people=[{"id": "nonexistent"}]
            )

            assert "No matches found" in result
            assert "Matched**: 0" in result

    @pytest.mark.asyncio
    async def test_bulk_reveal_credits_calculation(self, mock_mcp):
        """Test credit calculation for bulk reveal."""
        mock_response = {
            "status": "success",
            "matches": [
                {"id": "p1", "first_name": "A", "last_name": "B", "email": "a@b.com", "title": "X", "organization": {"name": "Y"}},
                {"id": "p2", "first_name": "C", "last_name": "D", "email": "c@d.com", "title": "Z", "organization": {"name": "W"}},
                {"id": "p3", "first_name": "E", "last_name": "F", "email": "e@f.com", "title": "Q", "organization": {"name": "R"}},
            ]
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            # 3 matches x 1 credit each = 3 credits
            result = await mock_mcp.tools["people_bulk_reveal"](
                people=[{"id": "p1"}, {"id": "p2"}, {"id": "p3"}],
                reveal_personal_emails=True,
                reveal_phone_number=False
            )

            assert "~3 credits" in result


# =============================================================================
# people_search organization_domains fix test
# =============================================================================

class TestPeopleSearchOrgDomains:
    """Tests for the organization_domains fix in people_search."""

    @pytest.mark.asyncio
    async def test_org_domains_converted_to_newline_string(self, mock_mcp):
        """Test that organization_domains is converted to newline-separated string."""
        mock_response = {
            "people": [],
            "pagination": {"total_entries": 0}
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            await mock_mcp.tools["people_search"](
                organization_domains=["google.com", "meta.com", "apple.com"]
            )

            # Verify the parameter is converted correctly
            call_args = mock_request.call_args
            data = call_args.args[2]
            assert "q_organization_domains" in data
            assert data["q_organization_domains"] == "google.com\nmeta.com\napple.com"
            # Should NOT have organization_domains key
            assert "organization_domains" not in data


# =============================================================================
# contact_create tests
# =============================================================================

class TestContactCreate:
    """Tests for the contact_create tool."""

    @pytest.mark.asyncio
    async def test_create_contact_basic(self, mock_mcp):
        """Test creating a basic contact."""
        mock_response = {
            "contact": {
                "id": "contact123",
                "first_name": "John",
                "last_name": "Smith",
                "email": "john@acme.com",
                "organization_name": "Acme Corp",
            }
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["contact_create"](
                first_name="John",
                last_name="Smith",
                email="john@acme.com",
                organization_name="Acme Corp"
            )

            # Verify API was called
            mock_request.assert_called_once()
            call_args = mock_request.call_args
            assert call_args.args[0] == "POST"
            assert call_args.args[1] == "/api/v1/contacts"
            # contact_create uses data= kwarg
            data = call_args.kwargs.get("data", call_args.args[2] if len(call_args.args) > 2 else {})
            assert data["first_name"] == "John"
            assert data["last_name"] == "Smith"

            # Verify output
            assert "Contact Created Successfully" in result
            assert "contact123" in result
            assert "John Smith" in result

    @pytest.mark.asyncio
    async def test_create_contact_with_dedupe(self, mock_mcp):
        """Test that run_dedupe is included by default."""
        mock_response = {
            "contact": {
                "id": "c1",
                "first_name": "Test",
                "last_name": "User",
            }
        }

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            await mock_mcp.tools["contact_create"](
                first_name="Test",
                last_name="User"
            )

            call_args = mock_request.call_args
            data = call_args.kwargs.get("data", call_args.args[2] if len(call_args.args) > 2 else {})
            assert data["run_dedupe"] == "true"

    @pytest.mark.asyncio
    async def test_create_contact_failure(self, mock_mcp):
        """Test handling when contact creation fails."""
        mock_response = {"error": "Something went wrong"}

        with patch("apollo_mcp.tools.people.make_request", new_callable=AsyncMock) as mock_request:
            mock_request.return_value = mock_response

            result = await mock_mcp.tools["contact_create"](
                first_name="Test",
                last_name="User"
            )

            assert "Failed to create contact" in result
