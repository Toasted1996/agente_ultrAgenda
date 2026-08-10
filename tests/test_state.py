import pytestcls

from app.agent.state import ConversationState, ConversationStateMachine, STATE_PROMPTS


class TestConversationState:
    def test_all_states_defined(self):
        expected = [
            "idle", "collecting_consent", "collecting_name", "collecting_rut",
            "collecting_phone", "collecting_email", "collecting_service",
            "collecting_entity", "collecting_datetime", "confirming",
            "scheduled", "cancelled", "escalated",
        ]
        for state in expected:
            assert ConversationState(state) is not None


class TestConversationStateMachine:
    def setup_method(self):
        self.sm = ConversationStateMachine()

    def test_idle_new_client_goes_to_consent(self):
        next_state = self.sm.next_state("idle", client_registered=False, context={})
        assert next_state == "collecting_consent"

    def test_idle_registered_client_goes_to_service(self):
        next_state = self.sm.next_state("idle", client_registered=True, context={})
        assert next_state == "collecting_service"

    def test_consent_accepted_goes_to_service(self):
        next_state = self.sm.next_state(
            "collecting_consent", client_registered=False, context={"consent": True}
        )
        assert next_state == "collecting_service"

    def test_consent_not_accepted_stays_in_consent(self):
        next_state = self.sm.next_state(
            "collecting_consent", client_registered=False, context={}
        )
        assert next_state == "collecting_consent"

    def test_service_goes_to_entity_when_niche_requires_it(self):
        next_state = self.sm.next_state(
            "collecting_service", False, {}, requires_entity=True
        )
        assert next_state == "collecting_entity"

    def test_service_skips_entity_when_niche_does_not_require_it(self):
        next_state = self.sm.next_state(
            "collecting_service", False, {}, requires_entity=False
        )
        assert next_state == "collecting_staff"

    def test_entity_goes_to_staff(self):
        assert self.sm.next_state("collecting_entity", False, {}) == "collecting_staff"

    def test_datetime_goes_to_name_when_not_registered(self):
        next_state = self.sm.next_state("collecting_datetime", client_registered=False, context={})
        assert next_state == "collecting_name"

    def test_datetime_goes_to_confirming_when_already_registered(self):
        next_state = self.sm.next_state("collecting_datetime", client_registered=True, context={})
        assert next_state == "confirming"

    def test_name_goes_to_rut(self):
        assert self.sm.next_state("collecting_name", False, {}) == "collecting_rut"

    def test_rut_goes_to_phone(self):
        assert self.sm.next_state("collecting_rut", False, {}) == "collecting_phone"

    def test_phone_goes_to_email(self):
        assert self.sm.next_state("collecting_phone", False, {}) == "collecting_email"

    def test_email_goes_to_confirming(self):
        assert self.sm.next_state("collecting_email", False, {}) == "confirming"

    def test_get_prompt_for_consent_contains_tenant_name(self):
        prompt = self.sm.get_prompt("collecting_consent", tenant_name="PetShop Demo")
        assert "PetShop Demo" in prompt

    def test_get_prompt_for_service_contains_services(self):
        prompt = self.sm.get_prompt("collecting_service", services="baño, corte, spa")
        assert "baño" in prompt

    def test_get_prompt_for_entity_uses_entity_label(self):
        prompt = self.sm.get_prompt("collecting_entity", entity_label="mascota")
        assert "mascota" in prompt.lower()

    def test_get_prompt_for_name_mentions_nombre(self):
        prompt = self.sm.get_prompt("collecting_name")
        assert "nombre" in prompt.lower()


class TestConversationStateAddsStaff:
    def test_collecting_staff_is_defined(self):
        assert ConversationState("collecting_staff") is not None


class TestConversationStateMachineStaffTransitions:
    def setup_method(self):
        self.sm = ConversationStateMachine()

    def test_service_goes_to_staff_when_no_entity_required(self):
        next_state = self.sm.next_state(
            "collecting_service", client_registered=True, context={}, requires_entity=False
        )
        assert next_state == "collecting_staff"

    def test_service_goes_to_entity_when_entity_required(self):
        next_state = self.sm.next_state(
            "collecting_service", client_registered=True, context={}, requires_entity=True
        )
        assert next_state == "collecting_entity"

    def test_entity_goes_to_staff(self):
        next_state = self.sm.next_state(
            "collecting_entity", client_registered=True, context={}, requires_entity=True
        )
        assert next_state == "collecting_staff"

    def test_staff_goes_to_datetime(self):
        next_state = self.sm.next_state(
            "collecting_staff", client_registered=True, context={}
        )
        assert next_state == "collecting_datetime"


class TestCollectingStaffPrompt:
    def test_prompt_includes_staff_options(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("collecting_staff", staff_options="Carla, Diego")
        assert "Carla, Diego" in prompt


class TestPromptVariants:
    def setup_method(self):
        self.sm = ConversationStateMachine()

    def test_collecting_service_variants_all_contain_services_placeholder(self):
        for _ in range(20):
            prompt = self.sm.get_prompt("collecting_service", services="baño, corte")
            assert "baño, corte" in prompt

    def test_collecting_name_variants_all_mention_nombre(self):
        for _ in range(20):
            prompt = self.sm.get_prompt("collecting_name")
            assert "nombre" in prompt.lower()

    def test_datetime_missing_time_prompt_includes_date_display(self):
        prompt = self.sm.get_prompt("collecting_datetime_missing_time", date_display="5 de agosto")
        assert "5 de agosto" in prompt

    def test_datetime_missing_date_prompt_includes_time_display(self):
        prompt = self.sm.get_prompt("collecting_datetime_missing_date", time_display="10:00")
        assert "10:00" in prompt

    def test_out_of_scope_prompt_includes_tenant_name(self):
        prompt = self.sm.get_prompt("out_of_scope", tenant_name="Barbería Demo")
        assert "Barbería Demo" in prompt


class TestExpandedVariantsAndNewKeys:
    def test_every_collecting_and_confirming_state_has_at_least_four_variants(self):
        multi_turn_states = [
            "collecting_service", "collecting_entity", "collecting_staff",
            "collecting_datetime", "collecting_datetime_missing_time",
            "collecting_datetime_missing_date", "collecting_name", "collecting_rut",
            "collecting_phone", "collecting_email", "confirming", "scheduled",
            "cancelled", "out_of_scope",
        ]
        for state in multi_turn_states:
            assert len(STATE_PROMPTS[state]) >= 4, f"{state} has fewer than 4 variants"

    def test_config_error_variants_all_mention_configuracion(self):
        assert len(STATE_PROMPTS["config_error"]) >= 3
        for variant in STATE_PROMPTS["config_error"]:
            assert "configuraci" in variant.lower()

    def test_faq_intro_variants_all_start_with_the_expected_anchor(self):
        assert len(STATE_PROMPTS["faq_intro"]) >= 3
        for variant in STATE_PROMPTS["faq_intro"]:
            assert "ℹ️ Información" in variant.format(tenant_name="Barbería Demo")

    def test_no_slots_has_variants(self):
        assert len(STATE_PROMPTS["no_slots"]) >= 3

    def test_get_prompt_config_error_formats_with_tenant_name(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("config_error", tenant_name="Barbería Demo")
        assert "configuraci" in prompt.lower()

    def test_get_prompt_faq_intro_formats_with_tenant_name(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("faq_intro", tenant_name="Barbería Demo")
        assert "Barbería Demo" in prompt

    def test_get_prompt_no_slots_needs_no_kwargs(self):
        sm = ConversationStateMachine()
        prompt = sm.get_prompt("no_slots")
        assert len(prompt) > 0
