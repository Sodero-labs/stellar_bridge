import asyncio
import logging
import omni.ext
import omni.usd
import omni.timeline
import omni.kit.app
from isaacsim.core.api.simulation_context import SimulationContext

from .config import SUB_PORT, PUB_PORT
from .moderator.moderator import Moderator
from .gui.panel import PanelManager

UPDATE_CALLBACK_NAME = 'stellar_bridge_update_callback'


class StellarBridge(omni.ext.IExt):
    """
    Main entry point for the Stellar Bridge Isaac Sim Extension.
    Managed by Sodero Co., Ltd.
    """

    _moderator = None

    def on_startup(self, ext_id: str):
        self.logger = logging.getLogger('stellar_bridge')
        self.logger.setLevel(logging.INFO)

        SimulationContext.clear_instance()
        self._simulation_context = SimulationContext()
        self.usd_context = omni.usd.get_context()

        extension_manager = omni.kit.app.get_app().get_extension_manager()
        extension_dict = extension_manager.get_extension_dict(ext_id)
        version = extension_dict.get("package", {}).get("version", "Unknown")

        self.logger.info(f"Stellar Bridge Startup (Version: {version})")

        if StellarBridge._moderator is None:
            StellarBridge._moderator = Moderator(
                sim_context=self._simulation_context,
                host='0.0.0.0',
                subscribe_port=SUB_PORT,
                publish_port=PUB_PORT,
            )

        self.stage_event_sub = self.usd_context.get_stage_event_stream().create_subscription_to_pop(
            self.on_stage_open, name="StageOpenedEvent"
        )

        timeline = omni.timeline.get_timeline_interface()
        self._timeline_subscription = timeline.get_timeline_event_stream().create_subscription_to_pop(
            self._on_timeline_event
        )

        self._panel_manager = PanelManager(
            ext_id=ext_id,
            device_update_function=StellarBridge._moderator.update_device_map,
            get_attr_fn=StellarBridge._moderator.get_device_attribute,
            set_attr_fn=StellarBridge._moderator.set_device_attribute
        )
        self._panel_manager.add_device_enable_status_change_callback(
            name='main',
            callback=StellarBridge._moderator.update_device_enable_status
        )

        asyncio.ensure_future(self.reset_project())
        self.logger.info("Stellar Bridge Initialization Complete")

    def on_shutdown(self):
        self.logger.info('Stellar Bridge Shutdown initiated')

        if self._simulation_context.physics_callback_exists(UPDATE_CALLBACK_NAME):
            self._simulation_context.remove_physics_callback(UPDATE_CALLBACK_NAME)

        if self._panel_manager:
            self._panel_manager.terminate()
            self._panel_manager = None

        if StellarBridge._moderator:
            self.logger.info('Stopping Moderator Server...')
            StellarBridge._moderator.stop()
            StellarBridge._moderator = None

        self.stage_event_sub = None
        self._timeline_subscription = None

        self.logger.info('Stellar Bridge Shutdown Complete')

    def on_start(self):
        self.logger.info('Simulation started: Bridge Active')
        if StellarBridge._moderator:
            StellarBridge._moderator.start()

    def on_stop(self):
        self.logger.info('Simulation stopped: Bridge Standby')
        if StellarBridge._moderator:
            StellarBridge._moderator.stop()
        asyncio.ensure_future(self.reset_project())

    def on_stage_open(self, event):
        if event.type == int(omni.usd.StageEventType.OPENED):
            self.logger.info("New Stage Opened: Resetting Project")
            asyncio.ensure_future(self.reset_project())

    async def reset_project(self):
        await self._simulation_context.initialize_simulation_context_async()

        if self._simulation_context.physics_callback_exists(UPDATE_CALLBACK_NAME):
            self._simulation_context.remove_physics_callback(UPDATE_CALLBACK_NAME)

        if StellarBridge._moderator:
            self._simulation_context.add_physics_callback(UPDATE_CALLBACK_NAME, StellarBridge._moderator.synchronize)
            StellarBridge._moderator.update_device_map()

    def _on_timeline_event(self, event):
        if event.type == int(omni.timeline.TimelineEventType.PLAY):
            self.on_start()
        elif event.type == int(omni.timeline.TimelineEventType.STOP):
            self.on_stop()
